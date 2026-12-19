"""Exercise the deployed Step Functions router and its transactional writes."""

import pytest

from api.tasks import cancel_task
from common.config import get_table_name
from common.dynamo import get_item, put_item
from scripts.local_tables import local_tables
from workflow.cloud import handler
from workflow.handlers import wf_finalize


@pytest.fixture
def ddb_env():
    with local_tables() as client:
        yield client


def test_claim_timeout_widens_then_escalates(ddb_env) -> None:
    put_item(
        ddb_env,
        get_table_name("Tasks"),
        {
            "taskId": "tk_w1",
            "offerId": "it_o1",
            "requestId": "it_r1",
            "qty": 10,
            "status": "offered",
            "attempt": 1,
            "tokens": {},
            "version": 1,
        },
    )
    current = handler({"taskId": "tk_w1"}, client=ddb_env)
    for attempt in (1, 2, 3):
        assert current["phase"] == "claim" and current["attempt"] == attempt
        current = handler(current, client=ddb_env)
    assert current["phase"] == "done"
    assert get_item(ddb_env, get_table_name("Tasks"), {"taskId": "tk_w1"})["status"] == "escalated"


def test_pickup_timeout_releases_and_increments_auto_reassigned(ddb_env) -> None:
    put_item(
        ddb_env,
        get_table_name("Tasks"),
        {
            "taskId": "tk_w2",
            "offerId": "it_o1",
            "requestId": "it_r1",
            "qty": 10,
            "status": "claimed",
            "claimedBy": "vol_1",
            "attempt": 1,
            "tokens": {},
            "version": 2,
        },
    )
    current = handler({"taskId": "tk_w2"}, client=ddb_env)
    assert current["phase"] == "pickup"
    next_round = handler(current, client=ddb_env)
    assert next_round["phase"] == "claim" and next_round["attempt"] == 2
    assert "claimedBy" not in get_item(ddb_env, get_table_name("Tasks"), {"taskId": "tk_w2"})

    stats = get_item(ddb_env, get_table_name("Stats"), {"counterName": "autoReassigned"})
    assert stats is not None
    assert stats["value"] == 1


def test_workflow_error_escalates_a_reassigning_task(ddb_env) -> None:
    put_item(
        ddb_env,
        get_table_name("Tasks"),
        {
            "taskId": "tk_escalate",
            "offerId": "it_o1",
            "requestId": "it_r1",
            "qty": 10,
            "status": "reassigning",
            "attempt": 2,
            "tokens": {"pickup": "synthetic-token"},
            "nonce": "synthetic-nonce",
            "lastCallback": "synthetic-callback",
            "version": 4,
        },
    )

    result = handler({"taskId": "tk_escalate", "phase": "escalate"}, client=ddb_env)

    task = get_item(ddb_env, get_table_name("Tasks"), {"taskId": "tk_escalate"})
    assert result == {"taskId": "tk_escalate", "status": "escalated"}
    assert task is not None and task["status"] == "escalated"
    assert not {"tokens", "nonce", "lastCallback"}.intersection(task)


def test_delivery_finalize_updates_task_request_and_counters(ddb_env) -> None:
    put_item(
        ddb_env,
        get_table_name("Items"),
        {
            "itemId": "it_r2",
            "type": "request",
            "itemKind": "blanket",
            "qtyTotal": 20,
            "qtyRemaining": 20,
            "status": "open",
            "version": 1,
        },
    )
    put_item(
        ddb_env,
        get_table_name("Tasks"),
        {
            "taskId": "tk_w3",
            "offerId": "it_o2",
            "requestId": "it_r2",
            "qty": 15,
            "status": "picked_up",
            "claimedBy": "vol_2",
            "attempt": 1,
            "tokens": {"delivery": "test"},
            "nonce": "old",
            "lastCallback": "old",
            "version": 3,
        },
    )
    assert handler({"taskId": "tk_w3"}, client=ddb_env)["phase"] == "delivery"
    fin_res = wf_finalize({"taskId": "tk_w3"}, client=ddb_env)
    assert fin_res["status"] == "delivered"

    done = get_item(ddb_env, get_table_name("Tasks"), {"taskId": "tk_w3"})
    assert not {"tokens", "nonce", "lastCallback"}.intersection(done)
    req = get_item(ddb_env, get_table_name("Items"), {"itemId": "it_r2"})
    assert req is not None
    assert req["qtyRemaining"] == 5

    stats = get_item(ddb_env, get_table_name("Stats"), {"counterName": "peopleCovered"})
    assert stats is not None
    assert stats["value"] == 15
    deliveries = get_item(ddb_env, get_table_name("Stats"), {"counterName": "deliveries"})
    assert deliveries["value"] == 1


def test_cancel_clears_callback_material(ddb_env):
    key = {"taskId": "tk_cancel"}
    fields = {
        "tokens": {"claim": "test"},
        "nonce": "old",
        "claimNonce": "old",
        "releaseCode": "old",
        "releaseFor": "old",
        "lastCallback": "old",
    }
    put_item(
        ddb_env, get_table_name("Tasks"), {**key, **fields, "status": "proposed", "version": 1}
    )
    assert cancel_task(ddb_env, "tk_cancel")[0] == 200
    assert not fields.keys() & get_item(ddb_env, get_table_name("Tasks"), key).keys()
