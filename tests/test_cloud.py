"""Drive the production Lambda entry points with Moto tables and no external traffic."""

import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from api.handler import lambda_handler
from common.config import get_table_name
from common.dynamo import get_item
from scripts.local_tables import local_tables
from scripts.telegram_setup import approve
from telegram import bot, webhook
from workflow import cloud


def test_callback_definition():
    definition = json.loads(Path("workflow.asl.json").read_text())
    states = definition["States"]
    for choice in states["Route"]["Choices"]:
        wait = states[choice["Next"]]
        assert wait["Resource"].endswith("lambda:invoke.waitForTaskToken")
        assert wait["Parameters"]["Payload"]["taskToken.$"] == "$$.Task.Token"
        assert wait["ResultPath"] is None and wait["Next"] == "Advance"
        assert wait["Catch"][0]["ErrorEquals"] == ["States.Timeout"]
        assert wait["Catch"][0]["Next"] == "Advance"


def test_state_machine_task_catches_and_routes_are_complete():
    """Keep all ASL control-flow targets reachable and route non-timeout errors safely."""
    definition = json.loads(Path("workflow.asl.json").read_text())
    states = definition["States"]
    assert "Escalate" in states and states["Escalate"].get("End") is True

    targets = {definition["StartAt"]}
    for name, state in states.items():
        if state["Type"] == "Task":
            assert state.get("Retry"), f"{name} must retry transient Lambda errors"
            assert state.get("Catch"), f"{name} must catch failures"
            expected_failure_target = "Failed" if name == "Escalate" else "Escalate"
            assert any(
                "States.ALL" in catcher["ErrorEquals"]
                and catcher["Next"] == expected_failure_target
                for catcher in state["Catch"]
            ), f"{name} must route uncaught failures to {expected_failure_target}"
        if "Next" in state:
            targets.add(state["Next"])
        if "Default" in state:
            targets.add(state["Default"])
        targets.update(choice["Next"] for choice in state.get("Choices", []))
        targets.update(catcher["Next"] for catcher in state.get("Catch", []))

    assert targets <= states.keys()

    reachable = {definition["StartAt"]}
    pending = [definition["StartAt"]]
    while pending:
        name = pending.pop()
        state = states[name]
        neighbors = []
        if "Next" in state:
            neighbors.append(state["Next"])
        if "Default" in state:
            neighbors.append(state["Default"])
        neighbors.extend(choice["Next"] for choice in state.get("Choices", []))
        neighbors.extend(catcher["Next"] for catcher in state.get("Catch", []))
        for target in neighbors:
            if target not in reachable:
                reachable.add(target)
                pending.append(target)
    assert reachable == states.keys()

    pickup_catches = states["AwaitPickup"]["Catch"]
    assert pickup_catches[0]["ErrorEquals"] == ["States.Timeout"]
    assert pickup_catches[0]["Next"] == "Advance"
    assert pickup_catches[1]["ErrorEquals"] == ["States.ALL"]
    assert pickup_catches[1]["Next"] == "Escalate"


@pytest.mark.parametrize("confirm_release", [False, True])
def test_bot_and_workflow(monkeypatch, confirm_release):
    with local_tables() as client, monkeypatch.context() as patch:
        patch.delenv("LOCAL_SIMULATION")
        patch.setenv("TELEGRAM_WEBHOOK_SECRET", "fake-secret")
        patch.setenv("STATE_MACHINE_ARN", "fake-arn")
        sent = Mock()
        patch.setattr(bot, "telegram", sent)
        sfn = Mock()
        import boto3

        real = boto3.client
        patch.setattr(
            boto3,
            "client",
            lambda service, **kw: sfn if service == "stepfunctions" else real(service, **kw),
        )

        def update(uid, data):
            event = {
                "headers": {"x-telegram-bot-api-secret-token": "fake-secret"},
                "body": json.dumps({"update_id": uid, **data}),
            }
            return webhook.handle_telegram_webhook(event, client=client, sfn_client=sfn)[1]

        def button(uid, user, data):
            return update(
                uid,
                {
                    "callback_query": {
                        "id": str(uid),
                        "from": {"id": user},
                        "data": data,
                        "message": {"chat": {"id": user, "type": "private"}},
                    }
                },
            )

        def api(path, body=None):
            res = lambda_handler(
                {
                    "rawPath": path,
                    "httpMethod": "POST" if body is not None else "GET",
                    "body": json.dumps(body or {}),
                    "headers": {"x-coordinator-key": "local"},
                },
                None,
            )
            assert res["statusCode"] == 200, res
            return json.loads(res["body"])

        for user in (10, 20, 30, 40):
            msg = {"chat": {"type": "private", "id": user}}
            update(user, {"message": {**msg, "text": "/start"}})
            area = sent.call_args.kwargs["reply_markup"]["inline_keyboard"][0][0]["callback_data"]
            button(user + 1, user, area)
            update(user + 2, {"message": {**msg, "text": "Synthetic volunteer"}})
            assert not get_item(client, get_table_name("Volunteers"), {"volunteerId": str(user)})[
                "active"
            ]
            approve(client, str(user))
        items = api(
            "/ingest",
            {
                "text": "30 blankets at Sector 4 Community Hall\nShelter needs 15 blankets at Bus Depot Shelter tonight"
            },
        )["items"]
        for row in items:
            api("/items/" + row["itemId"] + "/approve", {})
        task = api("/match/run", {})["proposals"][0]["taskId"]
        api("/tasks/" + task + "/dispatch", {})
        start = json.loads(sfn.start_execution.call_args.kwargs["input"])

        def step(event, phase):
            result = cloud.handler(event, client=client)
            assert result["phase"] == phase
            sent.reset_mock()
            cloud.handler({**result, "taskToken": "secret-" + phase}, client=client)
            return result, sent.call_args.kwargs["reply_markup"]["inline_keyboard"][0][0][
                "callback_data"
            ]

        current, claim = step(start, "claim")
        assert sent.call_count == 3
        assert button(50, 40, claim)["action"] == "not_assigned"
        update(91, {"message": {"chat": {"type": "private", "id": 30}, "text": "/stop"}})
        assert button(92, 30, claim)["action"] == "not_assigned"
        assert button(51, 10, claim)["action"] == "claim"
        assert button(51, 10, claim)["deduped"]
        assert button(52, 20, claim)["action"] == "already_taken"
        current, pickup = step(current, "pickup")
        assert (
            sent.call_args.kwargs["reply_markup"]["inline_keyboard"][0][0]["text"]
            == "Confirm pickup"
        )
        release = sent.call_args_list[0].kwargs["reply_markup"]["inline_keyboard"][0][0][
            "callback_data"
        ]
        assert button(93, 10, release.replace("|cant|", "|release|"))["action"] == "expired"
        assert button(94, 10, release)["action"] == "confirm_release"
        confirmation = sent.call_args.kwargs["reply_markup"]["inline_keyboard"][0][0][
            "callback_data"
        ]
        assert sfn.send_task_success.call_count == 1
        assert button(53, 20, pickup)["action"] == "not_assigned"
        if confirm_release:
            assert button(96, 20, confirmation)["action"] == "not_assigned"
            assert button(97, 10, confirmation)["action"] == "release"
        # A missed pickup or confirmed release opens a new round.
        current, reoffer = step(current, "claim")
        assert sent.call_count == 1 and sent.call_args.kwargs["chat_id"] == "40"
        assert button(54, 10, pickup)["action"] == "expired"
        assert button(55, 40, reoffer)["action"] == "claim"
        current, pickup = step(current, "pickup")
        assert button(95, 10, confirmation)["action"] == "expired"
        assert button(56, 40, pickup)["action"] == "pickup"
        current, delivery = step(current, "delivery")
        assert button(57, 10, delivery)["action"] == "not_assigned"
        assert button(58, 40, delivery)["action"] == "delivery"
        assert cloud.handler(current, client=client)["phase"] == "done"
        assert cloud.handler(current, client=client)["phase"] == "done"
        assert sfn.send_task_success.call_count == 4 + int(confirm_release)
        assert "secret-" not in json.dumps(api("/board"))
        stats = api("/stats")
        assert [
            stats[k]
            for k in ("peopleCovered", "deliveries", "autoReassigned", "doubleClaimsPrevented")
        ] == [15, 1, 1, 1]


def test_verify_keyboard(monkeypatch):
    sent = Mock(
        return_value={
            "reply_markup": {
                "inline_keyboard": [[{"text": "Confirm pickup", "callback_data": "pickup"}]]
            }
        }
    )
    monkeypatch.setattr(bot, "telegram", sent)
    bot.send("synthetic", "Test", [("Confirm pickup", "pickup")])
    with pytest.raises(RuntimeError, match="Unexpected Telegram keyboard"):
        bot.send("synthetic", "Test", [("Request release", "cant")])
