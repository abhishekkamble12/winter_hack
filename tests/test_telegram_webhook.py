"""Tests for POST /telegram/webhook (secret auth, dedupe, inline callbacks)."""

from __future__ import annotations

import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from unittest.mock import MagicMock

import boto3
import pytest
from botocore.exceptions import ClientError
from moto import mock_aws

from common.dynamo import get_item, put_item
from telegram.webhook import handle_telegram_webhook


@pytest.fixture
def ddb_env() -> Any:
    with mock_aws():
        os.environ["AWS_REGION"] = "ap-south-1"
        os.environ["TABLE_PREFIX"] = "blanket-run-tg"
        os.environ["TELEGRAM_WEBHOOK_SECRET"] = "tg-secret-123"
        client = boto3.client("dynamodb", region_name="ap-south-1")
        client.create_table(
            TableName="blanket-run-tg-Tasks",
            KeySchema=[{"AttributeName": "taskId", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "taskId", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
        client.create_table(
            TableName="blanket-run-tg-Items",
            KeySchema=[{"AttributeName": "itemId", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "itemId", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
        client.create_table(
            TableName="blanket-run-tg-ProcessedUpdates",
            KeySchema=[{"AttributeName": "dedupeKey", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "dedupeKey", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
        client.create_table(
            TableName="blanket-run-tg-Volunteers",
            KeySchema=[{"AttributeName": "volunteerId", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "volunteerId", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
        client.create_table(
            TableName="blanket-run-tg-Stats",
            KeySchema=[{"AttributeName": "counterName", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "counterName", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
        put_item(client, "blanket-run-tg-Volunteers", {"volunteerId": "555", "active": True})
        yield client


def test_webhook_rejects_bad_secret(ddb_env: Any) -> None:
    status, _ = handle_telegram_webhook(
        {"headers": {"X-Telegram-Bot-Api-Secret-Token": "wrong"}, "body": "{}"},
        client=ddb_env,
    )
    assert status == 401


def test_webhook_dedupes_and_drives_claim_pickup_delivery(ddb_env: Any) -> None:
    put_item(
        ddb_env,
        "blanket-run-tg-Tasks",
        {
            "taskId": "tk_tg1",
            "offerId": "it_o1",
            "requestId": "it_r1",
            "qty": 10,
            "status": "offered",
            "attempt": 1,
            "nonce": "n1",
            "offeredTo": ["555"],
            "leaseExpiresAt": "2099-01-01T00:00:00+00:00",
            "tokens": {"claim": "tok_c", "pickup": "tok_p", "delivery": "tok_d"},
            "version": 1,
        },
    )
    sfn = MagicMock()
    headers = {"X-Telegram-Bot-Api-Secret-Token": "tg-secret-123"}

    # 1. Claim callback
    s1, b1 = handle_telegram_webhook(
        {
            "headers": headers,
            "body": json.dumps(
                {
                    "update_id": 1001,
                    "callback_query": {
                        "id": "cb_1",
                        "from": {"id": 555},
                        "message": {"chat": {"id": 555, "type": "private"}},
                        "data": "v1|claim|tk_tg1|n1",
                    },
                }
            ),
        },
        client=ddb_env,
        sfn_client=sfn,
    )
    assert s1 == 200
    assert b1["action"] == "claim"
    sfn.send_task_success.assert_called_once()

    # 2. Duplicate update_id is deduped
    s_dup, b_dup = handle_telegram_webhook(
        {"headers": headers, "body": json.dumps({"update_id": 1001})},
        client=ddb_env,
        sfn_client=sfn,
    )
    assert s_dup == 200
    assert b_dup["deduped"] is True

    # A new phase replaces its button nonce.
    ddb_env.update_item(
        TableName="blanket-run-tg-Tasks",
        Key={"taskId": {"S": "tk_tg1"}},
        UpdateExpression="SET nonce = :n",
        ExpressionAttributeValues={":n": {"S": "n2"}},
    )
    # 3. Pickup callback
    s2, _ = handle_telegram_webhook(
        {
            "headers": headers,
            "body": json.dumps(
                {
                    "update_id": 1002,
                    "callback_query": {
                        "id": "cb_2",
                        "from": {"id": 555},
                        "message": {"chat": {"id": 555, "type": "private"}},
                        "data": "v1|pickup|tk_tg1|n2",
                    },
                }
            ),
        },
        client=ddb_env,
        sfn_client=sfn,
    )
    assert s2 == 200
    task = get_item(ddb_env, "blanket-run-tg-Tasks", {"taskId": "tk_tg1"})
    assert task is not None
    assert task["status"] == "picked_up"


@pytest.mark.parametrize(
    "chat", [{"id": 555, "type": "group"}, {"id": 222, "type": "private"}, None]
)
def test_callback_requires_own_private_chat(ddb_env, chat):
    cb = {
        "id": "check",
        "from": {"id": 555},
        "message": {"chat": chat},
        "data": "v1|claim|tk_test|nonce",
    }
    status, result = handle_telegram_webhook(
        {
            "headers": {"X-Telegram-Bot-Api-Secret-Token": "tg-secret-123"},
            "body": json.dumps({"update_id": 10, "callback_query": cb}),
        },
        client=ddb_env,
    )
    assert status == 200 and result["action"] == "invalid"


def _claim_update(
    update_id: int,
    callback_id: str,
    volunteer_id: int,
    task_id: str = "tk_race",
    nonce: str = "race-nonce",
) -> dict[str, Any]:
    return {
        "headers": {"X-Telegram-Bot-Api-Secret-Token": "tg-secret-123"},
        "body": json.dumps(
            {
                "update_id": update_id,
                "callback_query": {
                    "id": callback_id,
                    "from": {"id": volunteer_id},
                    "message": {"chat": {"id": volunteer_id, "type": "private"}},
                    "data": f"v1|claim|{task_id}|{nonce}",
                },
            }
        ),
    }


def test_webhook_claim_has_one_winner_across_twenty_volunteers(ddb_env):
    """Moto serializes writes; this verifies handler logic, not real contention."""
    volunteers = [str(1000 + index) for index in range(20)]
    for volunteer in volunteers:
        put_item(ddb_env, "blanket-run-tg-Volunteers", {"volunteerId": volunteer, "active": True})
    put_item(
        ddb_env,
        "blanket-run-tg-Tasks",
        {
            "taskId": "tk_race",
            "status": "offered",
            "nonce": "race-nonce",
            "offeredTo": volunteers,
            "leaseExpiresAt": "2099-01-01T00:00:00+00:00",
            "tokens": {"claim": "race-token"},
            "version": 1,
        },
    )
    barrier = threading.Barrier(20)
    sfn = MagicMock()
    update_lock = threading.Lock()

    class SerializedMotoClient:
        def __getattr__(self, name):
            return getattr(ddb_env, name)

        def update_item(self, **kwargs):
            with update_lock:
                return ddb_env.update_item(**kwargs)

    serialized_db = SerializedMotoClient()

    def attempt(index: int):
        barrier.wait(timeout=10)
        return handle_telegram_webhook(
            _claim_update(2000 + index, f"cb-race-{index}", 1000 + index),
            client=serialized_db,
            sfn_client=sfn,
        )

    with ThreadPoolExecutor(max_workers=20) as pool:
        results = list(pool.map(attempt, range(20)))

    actions = [body.get("action") for status, body in results if status == 200]
    assert actions.count("claim") == 1
    assert actions.count("already_taken") == 19
    task = get_item(ddb_env, "blanket-run-tg-Tasks", {"taskId": "tk_race"})
    assert task is not None
    assert task["status"] == "claimed"
    assert task["claimedBy"] in volunteers
    assert task["claimNonce"] == "race-nonce"
    assert task["lastCallback"] in {f"cb-race-{index}" for index in range(20)}
    assert task.get("updatedAt")
    stats = get_item(ddb_env, "blanket-run-tg-Stats", {"counterName": "doubleClaimsPrevented"})
    assert stats is not None and stats["value"] == 19
    sfn.send_task_success.assert_called_once()


def test_webhook_replayed_update_has_one_claim_and_one_workflow_effect(ddb_env):
    volunteer = "555"
    put_item(
        ddb_env,
        "blanket-run-tg-Tasks",
        {
            "taskId": "tk_replay",
            "status": "offered",
            "nonce": "replay-nonce",
            "offeredTo": [volunteer],
            "leaseExpiresAt": "2099-01-01T00:00:00+00:00",
            "tokens": {"claim": "replay-token"},
            "version": 1,
        },
    )
    sfn = MagicMock()
    event = _claim_update(
        3001, "cb-replay", int(volunteer), "tk_replay", "replay-nonce"
    )

    first = handle_telegram_webhook(event, client=ddb_env, sfn_client=sfn)
    replay = handle_telegram_webhook(event, client=ddb_env, sfn_client=sfn)

    assert first[1]["action"] == "claim"
    assert replay[1]["deduped"] is True
    sfn.send_task_success.assert_called_once()


@pytest.mark.parametrize(
    ("error_code", "expected_action"),
    [
        ("TaskTimedOut", "workflow_timed_out"),
        ("InvalidToken", "workflow_invalid_token"),
        ("ThrottlingException", "workflow_retry"),
    ],
)
def test_pickup_callback_does_not_acknowledge_failed_workflow_callback(
    ddb_env, monkeypatch, error_code, expected_action
):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN_PARAMETER", "/synthetic/bot-token")
    answer_callback = MagicMock()
    monkeypatch.setattr("telegram.webhook.telegram", answer_callback)
    put_item(
        ddb_env,
        "blanket-run-tg-Tasks",
        {
            "taskId": "tk_pickup_failure",
            "status": "claimed",
            "claimedBy": "555",
            "attempt": 1,
            "nonce": "pickup-nonce",
            "leaseExpiresAt": "2099-01-01T00:00:00+00:00",
            "tokens": {"pickup": "pickup-token"},
            "version": 2,
        },
    )
    sfn = MagicMock()
    sfn.send_task_success.side_effect = ClientError(
        {"Error": {"Code": error_code, "Message": "synthetic failure"}},
        "SendTaskSuccess",
    )
    event = {
        "headers": {"X-Telegram-Bot-Api-Secret-Token": "tg-secret-123"},
        "body": json.dumps(
            {
                "update_id": 4001,
                "callback_query": {
                    "id": "cb-pickup-failure",
                    "from": {"id": 555},
                    "message": {"chat": {"id": 555, "type": "private"}},
                    "data": "v1|pickup|tk_pickup_failure|pickup-nonce",
                },
            }
        ),
    }

    status, body = handle_telegram_webhook(event, client=ddb_env, sfn_client=sfn)

    assert status == 503
    assert body["action"] == expected_action
    update_marker = get_item(
        ddb_env,
        "blanket-run-tg-ProcessedUpdates",
        {"dedupeKey": "u:4001"},
    )
    callback_marker = get_item(
        ddb_env,
        "blanket-run-tg-ProcessedUpdates",
        {"dedupeKey": "cb:cb-pickup-failure"},
    )
    assert update_marker is not None and update_marker["retryAfter"] < int(time.time())
    assert callback_marker is not None and callback_marker["retryAfter"] < int(time.time())
    assert answer_callback.call_args.kwargs["text"] == {
        "workflow_timed_out": "The workflow timed out; ask the coordinator to check this task.",
        "workflow_invalid_token": "This button is no longer accepted; ask the coordinator to check this task.",
        "workflow_retry": "Not confirmed yet. Please retry.",
    }[expected_action]
    assert get_item(
        ddb_env,
        "blanket-run-tg-Stats",
        {"counterName": "autoReassigned"},
    ) is None
    from workflow.cloud import handler as workflow_handler

    next_phase = workflow_handler(
        {"taskId": "tk_pickup_failure", "phase": "pickup"},
        client=ddb_env,
    )
    assert next_phase["phase"] == "delivery"
    if error_code == "ThrottlingException":
        sfn.send_task_success.side_effect = None
        retried_status, retried_body = handle_telegram_webhook(
            event,
            client=ddb_env,
            sfn_client=sfn,
        )
        assert retried_status == 200 and retried_body["action"] == "pickup"
        assert sfn.send_task_success.call_count == 2


def test_failed_delivery_callback_can_be_retried_without_double_effect(ddb_env):
    put_item(
        ddb_env,
        "blanket-run-tg-Tasks",
        {
            "taskId": "tk_delivery_retry",
            "requestId": "it_delivery_retry",
            "qty": 5,
            "attempt": 1,
            "status": "picked_up",
            "claimedBy": "555",
            "nonce": "delivery-nonce",
            "leaseExpiresAt": "2099-01-01T00:00:00+00:00",
            "tokens": {"delivery": "delivery-token"},
            "version": 3,
        },
    )
    put_item(
        ddb_env,
        "blanket-run-tg-Items",
        {
            "itemId": "it_delivery_retry",
            "type": "request",
            "qtyRemaining": 10,
            "status": "open",
            "version": 1,
        },
    )
    sfn = MagicMock()
    sfn.send_task_success.side_effect = ClientError(
        {"Error": {"Code": "ThrottlingException", "Message": "synthetic failure"}},
        "SendTaskSuccess",
    )
    event = {
        "headers": {"X-Telegram-Bot-Api-Secret-Token": "tg-secret-123"},
        "body": json.dumps(
            {
                "update_id": 4002,
                "callback_query": {
                    "id": "cb-delivery-retry",
                    "from": {"id": 555},
                    "message": {"chat": {"id": 555, "type": "private"}},
                    "data": "v1|delivery|tk_delivery_retry|delivery-nonce",
                },
            }
        ),
    }

    failed = handle_telegram_webhook(event, client=ddb_env, sfn_client=sfn)
    assert failed[0] == 503
    assert failed[1]["action"] == "workflow_retry"
    assert get_item(
        ddb_env,
        "blanket-run-tg-Stats",
        {"counterName": "peopleCovered"},
    ) is None
    sfn.send_task_success.side_effect = None

    retried = handle_telegram_webhook(event, client=ddb_env, sfn_client=sfn)

    assert retried == (200, {"ok": True, "action": "delivery"})
    assert sfn.send_task_success.call_count == 2
    task = get_item(ddb_env, "blanket-run-tg-Tasks", {"taskId": "tk_delivery_retry"})
    assert task is not None and task["deliveryConfirmed"] is True
    assert get_item(
        ddb_env,
        "blanket-run-tg-ProcessedUpdates",
        {"dedupeKey": "u:4002"},
    ) is not None


def test_unretried_delivery_callback_is_finalized_by_timeout_path(ddb_env):
    from workflow.cloud import handler as workflow_handler

    put_item(
        ddb_env,
        "blanket-run-tg-Tasks",
        {
            "taskId": "tk_delivery_timeout",
            "requestId": "it_delivery_timeout",
            "qty": 5,
            "attempt": 1,
            "status": "picked_up",
            "claimedBy": "555",
            "nonce": "delivery-timeout-nonce",
            "leaseExpiresAt": "2099-01-01T00:00:00+00:00",
            "tokens": {"delivery": "delivery-timeout-token"},
            "version": 3,
        },
    )
    put_item(
        ddb_env,
        "blanket-run-tg-Items",
        {
            "itemId": "it_delivery_timeout",
            "type": "request",
            "qtyRemaining": 10,
            "status": "open",
            "version": 1,
        },
    )
    sfn = MagicMock()
    sfn.send_task_success.side_effect = ClientError(
        {"Error": {"Code": "ThrottlingException", "Message": "synthetic failure"}},
        "SendTaskSuccess",
    )
    event = {
        "headers": {"X-Telegram-Bot-Api-Secret-Token": "tg-secret-123"},
        "body": json.dumps(
            {
                "update_id": 4003,
                "callback_query": {
                    "id": "cb-delivery-timeout",
                    "from": {"id": 555},
                    "message": {"chat": {"id": 555, "type": "private"}},
                    "data": "v1|delivery|tk_delivery_timeout|delivery-timeout-nonce",
                },
            }
        ),
    }

    failed = handle_telegram_webhook(event, client=ddb_env, sfn_client=sfn)
    assert failed[0] == 503
    result = workflow_handler(
        {"taskId": "tk_delivery_timeout", "phase": "delivery"},
        client=ddb_env,
    )

    task = get_item(ddb_env, "blanket-run-tg-Tasks", {"taskId": "tk_delivery_timeout"})
    covered = get_item(
        ddb_env,
        "blanket-run-tg-Stats",
        {"counterName": "peopleCovered"},
    )
    deliveries = get_item(
        ddb_env,
        "blanket-run-tg-Stats",
        {"counterName": "deliveries"},
    )
    assert result["phase"] == "done"
    assert task is not None and task["status"] == "delivered"
    assert covered is not None and covered["value"] == 5
    assert deliveries is not None and deliveries["value"] == 1
