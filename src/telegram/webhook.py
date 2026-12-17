"""POST /telegram/webhook: secret-token auth, update_id dedupe, inline callbacks."""

from __future__ import annotations

import hmac
import json
import os
from datetime import datetime, timedelta, timezone
from typing import Any

import boto3
from botocore.exceptions import ClientError

from common.claim import claim_task
from common.config import get_table_name
from common.dynamo import get_dynamodb_client, get_item

IST = timezone(timedelta(hours=5, minutes=30), name="IST")


def _header(headers: dict[str, Any] | None, name: str) -> str:
    if not headers:
        return ""
    target = name.lower()
    for k, v in headers.items():
        if str(k).lower() == target:
            return str(v)
    return ""


def _dedupe(ddb: Any, key: str) -> bool:
    """Return True if this is the first time seeing key, False if duplicate."""
    try:
        ddb.put_item(
            TableName=get_table_name("ProcessedUpdates"),
            Item={"dedupeKey": {"S": key}},
            ConditionExpression="attribute_not_exists(dedupeKey)",
        )
        return True
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            return False
        raise


def _send_task_success(sfn: Any, token: str | None, output: dict[str, Any]) -> None:
    if not token:
        return
    try:
        sfn.send_task_success(taskToken=token, output=json.dumps(output))
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "")
        if code in ("TaskTimedOut", "InvalidToken", "TaskDoesNotExist"):
            return
        raise


def handle_telegram_webhook(
    event: dict[str, Any],
    *,
    client: Any | None = None,
    sfn_client: Any | None = None,
) -> tuple[int, dict[str, Any]]:
    expected_secret = os.environ.get("TELEGRAM_WEBHOOK_SECRET", "")
    provided_secret = _header(event.get("headers"), "X-Telegram-Bot-Api-Secret-Token")
    if not expected_secret or not hmac.compare_digest(provided_secret, expected_secret):
        return 401, {"error": "unauthorized"}

    try:
        payload = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        return 400, {"error": "bad_request"}

    ddb = get_dynamodb_client(client)
    update_id = payload.get("update_id")
    if update_id is not None and not _dedupe(ddb, f"u:{update_id}"):
        return 200, {"ok": True, "deduped": True}

    cb = payload.get("callback_query")
    if not isinstance(cb, dict):
        return 200, {"ok": True}

    cb_id = cb.get("id")
    if cb_id is not None and not _dedupe(ddb, f"cb:{cb_id}"):
        return 200, {"ok": True, "deduped": True}

    data = str(cb.get("data") or "")
    parts = data.split("|")
    if len(parts) < 3 or parts[0] != "v1":
        return 200, {"ok": True}

    action, task_id = parts[1], parts[2]
    volunteer_id = str((cb.get("from") or {}).get("id") or "unknown")
    sfn = sfn_client or boto3.client(
        "stepfunctions", region_name=os.environ.get("AWS_REGION", "ap-south-1")
    )
    tasks_table = get_table_name("Tasks")
    task = get_item(ddb, tasks_table, {"taskId": task_id})
    if not task:
        return 200, {"ok": True}
    tokens = task.get("tokens") or {}

    if action == "claim":
        lease_exp = datetime.now(IST) + timedelta(minutes=10)
        res = claim_task(task_id, volunteer_id, lease_exp, client=ddb)
        if res.success:
            _send_task_success(sfn, tokens.get("claim"), {"taskId": task_id, "claimedBy": volunteer_id})
    elif action == "pickup":
        try:
            ddb.update_item(
                TableName=tasks_table,
                Key={"taskId": {"S": task_id}},
                UpdateExpression="SET #status = :picked_up",
                ConditionExpression="#status = :claimed AND claimedBy = :vol",
                ExpressionAttributeNames={"#status": "status"},
                ExpressionAttributeValues={
                    ":picked_up": {"S": "picked_up"},
                    ":claimed": {"S": "claimed"},
                    ":vol": {"S": volunteer_id},
                },
            )
            _send_task_success(sfn, tokens.get("pickup"), {"taskId": task_id, "pickedUpBy": volunteer_id})
        except ClientError:
            pass
    elif action == "delivery":
        _send_task_success(sfn, tokens.get("delivery"), {"taskId": task_id, "deliveredBy": volunteer_id})

    return 200, {"ok": True, "action": action, "taskId": task_id}
