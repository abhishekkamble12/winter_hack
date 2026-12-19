"""Tests for POST /telegram/webhook (secret auth, dedupe, inline callbacks)."""

from __future__ import annotations

import json
import os
from typing import Any
from unittest.mock import MagicMock

import boto3
import pytest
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
