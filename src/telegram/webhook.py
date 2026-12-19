"""Authenticated Telegram updates. Only opaque button IDs leave the backend."""

import hmac
import json
import os
from datetime import UTC, datetime

import boto3
from botocore.exceptions import ClientError

from common.config import get_table_name
from common.dynamo import get_dynamodb_client, get_item, put_item, serialize_item
from common.parameters import secret
from telegram.bot import register, telegram


def _complete(sfn, token, task_id, action):
    try:
        sfn.send_task_success(
            taskToken=token, output=json.dumps({"taskId": task_id, "action": action})
        )
    except ClientError as exc:
        if exc.response["Error"]["Code"] not in {
            "TaskTimedOut",
            "InvalidToken",
            "TaskDoesNotExist",
        }:
            raise


def _button(db, cb, sfn):
    parts = str(cb.get("data", "")).split("|")
    user = str((cb.get("from") or {}).get("id") or "")
    if not user or not cb.get("id") or parts[0] != "v1":
        return "invalid"
    if len(parts) == 3 and parts[1] == "regarea":
        message = cb.get("message", {})
        if str(message.get("chat", {}).get("id")) == user:
            register(db, message, parts[2])
        return "area"
    if len(parts) != 4:
        return "invalid"
    _, action, task_id, nonce = parts
    phase = "pickup" if action == "cant" else action
    expected = {"claim": "offered", "pickup": "claimed", "delivery": "picked_up"}.get(phase)
    table = get_table_name("Tasks")
    task = get_item(db, table, {"taskId": task_id})
    if not expected or not task or not nonce:
        return "expired"
    if (
        action == "claim"
        and task.get("claimNonce") == nonce
        and user in task.get("offeredTo", [])
        and task.get("claimedBy") != user
    ):
        # Each competing volunteer contributes at most once per round.
        try:
            db.transact_write_items(
                TransactItems=[
                    {
                        "Put": {
                            "TableName": get_table_name("ProcessedUpdates"),
                            "Item": serialize_item({"dedupeKey": f"loss:{task_id}:{nonce}:{user}"}),
                            "ConditionExpression": "attribute_not_exists(dedupeKey)",
                        }
                    },
                    {
                        "Update": {
                            "TableName": get_table_name("Stats"),
                            "Key": serialize_item({"counterName": "doubleClaimsPrevented"}),
                            "UpdateExpression": "ADD #v :one",
                            "ExpressionAttributeNames": {"#v": "value"},
                            "ExpressionAttributeValues": serialize_item({":one": 1}),
                        }
                    },
                ]
            )
        except ClientError as exc:
            if not any(
                r.get("Code") == "ConditionalCheckFailed"
                for r in exc.response.get("CancellationReasons", [])
            ):
                raise
        return "already_taken"
    token = task.get("tokens", {}).get(phase)
    if not token or nonce != task.get("nonce"):
        return "expired"
    if (phase == "claim" and user not in task.get("offeredTo", [])) or (
        phase != "claim" and task.get("claimedBy") != user
    ):
        return "not_assigned"
    if task.get("lastCallback") != cb["id"]:
        if task["status"] != expected or task.get("deliveryConfirmed") or task.get("declined"):
            return "expired"
        if datetime.fromisoformat(task["leaseExpiresAt"]) <= datetime.now(UTC):
            return "expired"
        changes = {
            "claim": {"status": "claimed", "claimedBy": user, "claimNonce": nonce},
            "pickup": {"status": "picked_up"},
            "delivery": {"deliveryConfirmed": True},
            "cant": {"declined": True},
        }[action]
        updated = {
            **task,
            **changes,
            "version": task["version"] + 1,
            "lastCallback": cb["id"],
            "updatedAt": datetime.now(UTC).isoformat(),
        }
        try:
            put_item(
                db,
                table,
                updated,
                ConditionExpression="#v = :v AND #s = :s AND nonce = :n",
                ExpressionAttributeNames={"#v": "version", "#s": "status"},
                ExpressionAttributeValues=serialize_item(
                    {":v": task["version"], ":s": expected, ":n": nonce}
                ),
            )
        except ClientError as exc:
            if exc.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
            if (
                phase == "claim"
                and get_item(db, table, {"taskId": task_id}).get("claimNonce") == nonce
            ):
                return _button(db, cb, sfn)
            return "expired"
    _complete(sfn or boto3.client("stepfunctions"), token, task_id, action)
    return action


def handle_telegram_webhook(event, *, client=None, sfn_client=None):
    expected = secret("TELEGRAM_WEBHOOK_SECRET")
    headers = {k.lower(): str(v) for k, v in (event.get("headers") or {}).items()}
    if not expected or not hmac.compare_digest(
        expected.encode(), headers.get("x-telegram-bot-api-secret-token", "").encode()
    ):
        return 401, {"error": "unauthorized"}
    try:
        payload = json.loads(event.get("body") or "{}")
    except (ValueError, TypeError):
        return 400, {"error": "bad_request"}
    if not isinstance(payload, dict) or type(payload.get("update_id")) is not int:
        return 400, {"error": "bad_request"}
    db = get_dynamodb_client(client)
    table = get_table_name("ProcessedUpdates")
    cb = payload.get("callback_query") or {}
    keys = [{"dedupeKey": "u:" + str(payload["update_id"])}]
    if cb.get("id"):
        keys.append({"dedupeKey": "cb:" + str(cb["id"])})
    if any(get_item(db, table, key) for key in keys):
        return 200, {"ok": True, "deduped": True}
    if cb:
        result = _button(db, cb, sfn_client)
        if os.getenv("TELEGRAM_BOT_TOKEN_PARAMETER") or os.getenv("TELEGRAM_BOT_TOKEN"):
            try:
                telegram(
                    "answerCallbackQuery",
                    callback_query_id=cb["id"],
                    text={
                        "already_taken": "Already taken.",
                        "expired": "This button has expired.",
                        "not_assigned": "This pickup is assigned to another volunteer.",
                        "claim": "You have this pickup.",
                        "cant": "We will offer it again.",
                        "delivery": "Delivery received.",
                        "pickup": "Pickup confirmed.",
                    }.get(result, "Received."),
                )
            except RuntimeError:
                pass
    else:
        register(db, payload.get("message") or {})
        result = "registration"
    for key in keys:
        put_item(db, table, key)
    return 200, {"ok": True, "action": result}


def lambda_handler(event, context):
    status, body = handle_telegram_webhook(event)
    return {
        "statusCode": status,
        "body": json.dumps(body),
        "headers": {"content-type": "application/json"},
    }
