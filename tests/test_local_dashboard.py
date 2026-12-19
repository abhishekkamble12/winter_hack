"""Exercise the same table indexes and concrete paths as the local dashboard."""

import json

from api.handler import lambda_handler
from scripts.local_tables import local_tables


def call(method, path, body=None, expected=200, key="local"):
    event = {
        "httpMethod": method,
        "rawPath": path,
        "headers": {"x-coordinator-key": key},
        "body": json.dumps(body or {}),
    }
    res = lambda_handler(event, None)
    assert res["statusCode"] == expected, res
    return json.loads(res["body"])


def test_local_review_and_match():
    with local_tables():
        call("GET", "/board", key="wrong", expected=401)
        assert call("GET", "/stats")["peopleCovered"] == 0
        items = call(
            "POST",
            "/ingest",
            {
                "text": "30 blankets at Sector 4 Community Hall\nShelter needs 15 blankets at Bus Depot Shelter tonight"
            },
        )["items"]
        assert len(items) == 2
        assert len(call("GET", "/board")["items"]["pending_review"]) == 2
        for item in items:
            path = "/items/" + item["itemId"]
            call("PATCH", path, {"status": "open"}, 422)
            call("PATCH", path, {"qtyTotal": 10})
            call("POST", path + "/approve", {"version": 1}, 409)
            call("POST", path + "/approve")
            call("POST", path + "/reject", expected=409)
        assert call("POST", "/match/run", {"dryRun": True})["proposals"][0]["qty"] == 10
        assert len(call("POST", "/match/run")["proposals"]) == 1
        assert call("POST", "/match/run")["proposals"] == []
        board = call("GET", "/board")
        assert len(board["items"]["open"]) == 2
        assert len(board["tasks"]["proposed"]) == 1
        assert "tokens" not in board["tasks"]["proposed"][0]


def proposal():
    items = call(
        "POST",
        "/ingest",
        {
            "text": "30 blankets at Sector 4 Community Hall\nShelter needs 15 blankets at Bus Depot Shelter tonight"
        },
    )["items"]
    for item in items:
        call("POST", "/items/" + item["itemId"] + "/approve")
    return call("POST", "/match/run")["proposals"][0]["taskId"]


def volunteer(task, action, name="Asha", expected=200):
    return call(
        "POST",
        "/telegram/webhook",
        {"taskId": task, "action": action, "volunteerId": name},
        expected,
    )


def test_dispatch_claim_pickup_and_confirm_once():
    with local_tables():
        task = proposal()
        path = "/tasks/" + task
        volunteer(task, "claim", expected=409)
        call("POST", path + "/dispatch")
        call("POST", path + "/dispatch", expected=409)
        assert call("POST", "/match/run")["proposals"] == []
        volunteer(task, "claim")
        volunteer(task, "claim")
        assert volunteer(task, "claim", "Kabir", 409)["error"] == "already_taken"
        call("POST", path + "/cancel", expected=409)
        volunteer(task, "delivery", expected=409)
        volunteer(task, "pickup", "Kabir", 403)
        volunteer(task, "pickup")
        volunteer(task, "pickup", expected=409)
        assert call("POST", "/match/run")["proposals"] == []
        volunteer(task, "delivery", "Kabir", 403)
        volunteer(task, "delivery")
        volunteer(task, "delivery", expected=409)
        call("POST", path + "/cancel", expected=409)
        board = call("GET", "/board")
        assert board["tasks"]["delivered"][0]["claimedBy"] == "Asha"
        assert board["items"]["fulfilled"][0]["qtyRemaining"] == 0
        assert board["items"]["partially_assigned"][0]["qtyRemaining"] == 15
        stats = call("GET", "/stats")
        assert (stats["peopleCovered"], stats["deliveries"], stats["doubleClaimsPrevented"]) == (
            15,
            1,
            1,
        )


def test_partial_reservation_counts_once_through_delivery():
    from common.dynamo import get_item

    with local_tables() as db:
        task = proposal()
        path = "/tasks/" + task
        edited = call("PATCH", path, {"qty": 6})
        key = {"itemId": edited["requestId"]}
        call("POST", path + "/dispatch")
        assert get_item(db, "blanket-local-Items", key)["qtyReserved"] == 6
        other = call("POST", "/match/run")["proposals"]
        assert [proposal["qty"] for proposal in other] == [9]
        call("PATCH", "/tasks/" + other[0]["taskId"], {"qty": 9})
        for action in ("claim", "pickup", "delivery"):
            volunteer(task, action)
        request = get_item(db, "blanket-local-Items", key)
        assert (request["qtyReserved"], request["qtyRemaining"]) == (0, 9)
        assert call("POST", "/match/run")["proposals"] == []


def test_cancel_proposed_or_reserved_only_once():
    with local_tables():
        task = proposal()
        call("POST", f"/tasks/{task}/cancel")
        task = call("POST", "/match/run")["proposals"][0]["taskId"]
        call("POST", f"/tasks/{task}/dispatch")
        call("POST", f"/tasks/{task}/cancel")
        call("POST", f"/tasks/{task}/cancel", expected=409)
        volunteer(task, "claim", expected=409)
        board = call("GET", "/board")
        assert len(board["tasks"]["cancelled"]) == 2
        assert sorted(i["qtyRemaining"] for i in board["items"]["open"]) == [15, 30]
        assert call("POST", "/match/run")["proposals"][0]["qty"] == 15
        assert call("GET", "/stats")["deliveries"] == 0


def test_simulator_is_local_only(monkeypatch):
    with local_tables(), monkeypatch.context() as patch:
        call("POST", "/telegram/webhook", key="wrong", expected=401)
        patch.delenv("LOCAL_SIMULATION")
        call("POST", "/telegram/webhook", expected=404)


def test_proposal_validation_and_reallocation():
    with local_tables():
        task = proposal()
        path = "/tasks/" + task
        for bad in (
            {"qty": 0},
            {"qty": 16},
            {"qty": True},
            {"status": "offered"},
            {"offerId": "missing"},
        ):
            call("PATCH", path, bad, 422)
        changed = call("PATCH", path, {"qty": 10, "version": 1})
        assert changed["version"] == 2
        call("PATCH", path, {"qty": 12, "version": 1}, 409)
        assert call("POST", "/match/run")["proposals"][0]["qty"] == 5
        call("PATCH", path, {"qty": 11}, 422)
        other = call("POST", "/ingest", {"text": "12 blankets at Bus Depot Shelter"})["items"][0][
            "itemId"
        ]
        call("POST", f"/items/{other}/approve")
        assert call("PATCH", path, {"offerId": other})["offerId"] == other
        call("POST", path + "/dispatch")
        call("PATCH", path, {"qty": 5}, 409)


def advance(client, state):
    from datetime import datetime

    from workflow.local import process_deadlines

    task = call("GET", "/board")["tasks"][state][0]
    due = datetime.fromisoformat(task["leaseExpiresAt"])
    process_deadlines(client, due)
    process_deadlines(client, due)


def test_missed_pickup_reassigns_once():
    with local_tables() as client:
        task = proposal()
        call("POST", f"/tasks/{task}/dispatch")
        volunteer(task, "claim")
        advance(client, "claimed")
        new = call("GET", "/board")["tasks"]["offered"][0]
        assert new["attempt"] == 2 and not new["claimedBy"]
        assert call("GET", "/stats")["autoReassigned"] == 1
        volunteer(task, "pickup", expected=403)
        volunteer(task, "claim", expected=403)
        volunteer(task, "claim", "Ravi")
        volunteer(task, "pickup", "Ravi")
        volunteer(task, "delivery", "Ravi")
        assert call("GET", "/stats")["peopleCovered"] == 15


def test_unclaimed_escalation_releases_only_on_cancel():
    with local_tables() as client:
        task = proposal()
        call("POST", f"/tasks/{task}/dispatch")
        for _ in range(3):
            advance(client, "offered")
        assert call("GET", "/board")["tasks"]["escalated"][0]["attempt"] == 3
        call("POST", f"/tasks/{task}/cancel")
        assert call("GET", "/stats")["autoReassigned"] == 0


def test_delivery_timeout_does_not_reoffer_or_restore_stock():
    with local_tables() as client:
        task = proposal()
        call("POST", f"/tasks/{task}/dispatch")
        volunteer(task, "claim")
        volunteer(task, "pickup")
        advance(client, "picked_up")
        assert call("GET", "/board")["tasks"]["escalated"][0]["timeoutReason"] == "delivery"
        call("POST", f"/tasks/{task}/cancel", expected=409)
        assert call("POST", "/match/run")["proposals"] == []
        assert call("GET", "/stats")["deliveries"] == 0
