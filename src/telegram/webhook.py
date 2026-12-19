"""Authenticated Telegram updates. Only opaque button IDs leave the backend."""

import hmac
import json
import os
import secrets
import time
from datetime import UTC, datetime

import boto3
from botocore.exceptions import ClientError

from common.config import get_table_name
from common.dynamo import get_dynamodb_client, get_item, put_item, serialize_item
from common.parameters import secret
from telegram.bot import register, send, telegram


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
    sender = cb.get("from")
    message = cb.get("message")
    chat = message.get("chat") if isinstance(message, dict) else None
    if (
        not isinstance(sender, dict)
        or type(sender.get("id")) is not int
        or not isinstance(chat, dict)
        or chat.get("type") != "private"
        or chat.get("id") != sender["id"]
        or not cb.get("id")
        or parts[0] != "v1"
    ):
        return "invalid"
    user = str(sender["id"])
    if len(parts) == 3 and parts[1] == "regarea":
        register(db, message, parts[2])
        return "area"
    if len(parts) != 4:
        return "invalid"
    _, action, task_id, nonce = parts
    phase = "pickup" if action in {"cant", "release"} else action
    expected = {"claim": "offered", "pickup": "claimed", "delivery": "picked_up"}.get(phase)
    if not expected or not task_id or not nonce:
        return "expired"
    table = get_table_name("Tasks")
    task = get_item(db, table, {"taskId": task_id})
    if not task:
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
                            "Item": serialize_item(
                                {
                                    "dedupeKey": f"loss:{task_id}:{nonce}:{user}",
                                    "expiresAt": int(time.time()) + 604800,
                                }
                            ),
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
    if action == "release":
        if nonce != task.get("releaseCode") or task.get("releaseFor") != task.get("nonce"):
            return "expired"
        nonce = task.get("nonce")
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
        if action == "cant":
            code = secrets.token_hex(8)
            try:
                put_item(
                    db,
                    table,
                    {
                        **task,
                        "releaseCode": code,
                        "releaseFor": nonce,
                        "version": task["version"] + 1,
                    },
                    ConditionExpression="#v = :v",
                    ExpressionAttributeNames={"#v": "version"},
                    ExpressionAttributeValues=serialize_item({":v": task["version"]}),
                )
            except ClientError as exc:
                if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                    return "expired"
                raise
            send(
                user,
                "Your claim is still active. Only confirm release if you cannot pick up. Otherwise use the pickup button.",
                [("Confirm release", f"v1|release|{task_id}|{code}")],
            )
            return "confirm_release"
        changes = {
            "claim": {"status": "claimed", "claimedBy": user, "claimNonce": nonce},
            "pickup": {"status": "picked_up"},
            "delivery": {"deliveryConfirmed": True},
            "release": {"declined": True},
        }[action]
        updated = {
            **task,
            **changes,
            "version": task["version"] + 1,
            "lastCallback": cb["id"],
            "updatedAt": datetime.now(UTC).isoformat(),
        }
        try:
            write = {
                "TableName": table,
                "Item": serialize_item(updated),
                "ConditionExpression": "#v = :v AND #s = :s AND nonce = :n",
                "ExpressionAttributeNames": {"#v": "version", "#s": "status"},
                "ExpressionAttributeValues": serialize_item(
                    {":v": task["version"], ":s": expected, ":n": nonce}
                ),
            }
            if phase == "claim":
                db.transact_write_items(
                    TransactItems=[
                        {
                            "ConditionCheck": {
                                "TableName": get_table_name("Volunteers"),
                                "Key": serialize_item({"volunteerId": user}),
                                "ConditionExpression": "#active = :yes",
                                "ExpressionAttributeNames": {"#active": "active"},
                                "ExpressionAttributeValues": serialize_item({":yes": True}),
                            }
                        },
                        {"Put": write},
                    ]
                )
            else:
                db.put_item(**write)
        except ClientError as exc:
            reasons = exc.response.get("CancellationReasons", [])
            if reasons and reasons[0].get("Code") == "ConditionalCheckFailed":
                return "not_assigned"
            if exc.response["Error"]["Code"] != "ConditionalCheckFailedException" and not (
                len(reasons) > 1 and reasons[1].get("Code") == "ConditionalCheckFailed"
            ):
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
    cb = payload.get("callback_query", {})
    message = payload.get("message", {})
    if (
        not isinstance(cb, dict)
        or not isinstance(message, dict)
        or not isinstance(message.get("chat", {}), dict)
    ):
        return 400, {"error": "bad_request"}
    keys = [{"dedupeKey": "u:" + str(payload["update_id"])}]
    if cb.get("id"):
        keys.append({"dedupeKey": "cb:" + str(cb["id"])})
    now = int(time.time())
    for key in keys:
        existing = get_item(db, table, key)
        if existing and "retryAfter" not in existing:
            return 200, {"ok": True, "deduped": True}
    # Serialize registration retries. A crashed invocation can be retried after its lease.
    if not cb:
        try:
            put_item(
                db,
                table,
                {**keys[0], "retryAfter": now + 30, "expiresAt": now + 604800},
                ConditionExpression="attribute_not_exists(dedupeKey) OR retryAfter < :now",
                ExpressionAttributeValues=serialize_item({":now": now}),
            )
        except ClientError as exc:
            if exc.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
            return 503, {"error": "registration_in_progress"}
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
                        "confirm_release": "Your claim is still active.",
                        "release": "We will offer it again.",
                        "delivery": "Delivery received.",
                        "pickup": "Pickup confirmed.",
                    }.get(result, "Received."),
                )
            except RuntimeError:
                pass
    else:
        register(db, message)
        result = "registration"
    for key in keys:
        put_item(db, table, {**key, "expiresAt": now + 604800})
    return 200, {"ok": True, "action": result}


def lambda_handler(event, context):
    status, body = handle_telegram_webhook(event)
    return {
        "statusCode": status,
        "body": json.dumps(body),
        "headers": {"content-type": "application/json"},
    }
