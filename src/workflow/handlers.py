"""Step Functions task lifecycle handlers (waitForTaskToken + DynamoDB)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from botocore.exceptions import ClientError

from common.config import get_table_name
from common.dynamo import get_dynamodb_client, get_item

IST = timezone(timedelta(hours=5, minutes=30), name="IST")


def _now_iso() -> str:
    return datetime.now(IST).isoformat(timespec="seconds")


def wf_init(
    event: dict[str, Any], _context: Any = None, *, client: Any | None = None
) -> dict[str, Any]:
    task_id = str(event["taskId"])
    ddb = get_dynamodb_client(client)
    task = get_item(ddb, get_table_name("Tasks"), {"taskId": task_id})
    if not task or task.get("status") != "offered":
        raise RuntimeError(f"Task {task_id} not in offered state")
    return {"taskId": task_id, "attempt": int(task.get("attempt", 1))}


def wf_offer(
    event: dict[str, Any], _context: Any = None, *, client: Any | None = None
) -> dict[str, Any]:
    task_id = str(event["taskId"])
    task_token = str(event["taskToken"])
    ddb = get_dynamodb_client(client)
    ddb.update_item(
        TableName=get_table_name("Tasks"),
        Key={"taskId": {"S": task_id}},
        UpdateExpression="SET tokens.#claim = :tok, updatedAt = :now",
        ConditionExpression="#status IN (:offered, :reassigning)",
        ExpressionAttributeNames={"#claim": "claim", "#status": "status"},
        ExpressionAttributeValues={
            ":tok": {"S": task_token},
            ":now": {"S": _now_iso()},
            ":offered": {"S": "offered"},
            ":reassigning": {"S": "reassigning"},
        },
    )
    return {"taskId": task_id, "phase": "claim"}


def wf_widen(
    event: dict[str, Any], _context: Any = None, *, client: Any | None = None
) -> dict[str, Any]:
    task_id = str(event["taskId"])
    ddb = get_dynamodb_client(client)
    res = ddb.update_item(
        TableName=get_table_name("Tasks"),
        Key={"taskId": {"S": task_id}},
        UpdateExpression="SET attempt = attempt + :one, #status = :offered, updatedAt = :now",
        ExpressionAttributeNames={"#status": "status"},
        ExpressionAttributeValues={
            ":one": {"N": "1"},
            ":offered": {"S": "offered"},
            ":now": {"S": _now_iso()},
        },
        ReturnValues="ALL_NEW",
    )
    new_attempt = int(res["Attributes"]["attempt"]["N"])
    return {"taskId": task_id, "attempt": new_attempt}


def wf_pickup(
    event: dict[str, Any], _context: Any = None, *, client: Any | None = None
) -> dict[str, Any]:
    task_id = str(event["taskId"])
    task_token = str(event["taskToken"])
    ddb = get_dynamodb_client(client)
    ddb.update_item(
        TableName=get_table_name("Tasks"),
        Key={"taskId": {"S": task_id}},
        UpdateExpression="SET tokens.#pickup = :tok, updatedAt = :now",
        ConditionExpression="#status = :claimed",
        ExpressionAttributeNames={"#pickup": "pickup", "#status": "status"},
        ExpressionAttributeValues={
            ":tok": {"S": task_token},
            ":now": {"S": _now_iso()},
            ":claimed": {"S": "claimed"},
        },
    )
    return {"taskId": task_id, "phase": "pickup"}


def wf_release(
    event: dict[str, Any], _context: Any = None, *, client: Any | None = None
) -> dict[str, Any]:
    task_id = str(event["taskId"])
    ddb = get_dynamodb_client(client)
    try:
        ddb.update_item(
            TableName=get_table_name("Tasks"),
            Key={"taskId": {"S": task_id}},
            UpdateExpression="SET #status = :reassigning, claimedBy = :null, updatedAt = :now",
            ConditionExpression="#status = :claimed",
            ExpressionAttributeNames={"#status": "status"},
            ExpressionAttributeValues={
                ":reassigning": {"S": "reassigning"},
                ":claimed": {"S": "claimed"},
                ":null": {"NULL": True},
                ":now": {"S": _now_iso()},
            },
        )
        ddb.update_item(
            TableName=get_table_name("Stats"),
            Key={"counterName": {"S": "autoReassigned"}},
            UpdateExpression="ADD #v :one",
            ExpressionAttributeNames={"#v": "value"},
            ExpressionAttributeValues={":one": {"N": "1"}},
        )
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") != "ConditionalCheckFailedException":
            raise
    return {"taskId": task_id, "status": "reassigning"}


def wf_delivery(
    event: dict[str, Any], _context: Any = None, *, client: Any | None = None
) -> dict[str, Any]:
    task_id = str(event["taskId"])
    task_token = str(event["taskToken"])
    ddb = get_dynamodb_client(client)
    ddb.update_item(
        TableName=get_table_name("Tasks"),
        Key={"taskId": {"S": task_id}},
        UpdateExpression="SET tokens.#delivery = :tok, updatedAt = :now",
        ConditionExpression="#status = :picked_up",
        ExpressionAttributeNames={"#delivery": "delivery", "#status": "status"},
        ExpressionAttributeValues={
            ":tok": {"S": task_token},
            ":now": {"S": _now_iso()},
            ":picked_up": {"S": "picked_up"},
        },
    )
    return {"taskId": task_id, "phase": "delivery"}


def wf_finalize(
    event: dict[str, Any], _context: Any = None, *, client: Any | None = None
) -> dict[str, Any]:
    task_id = str(event["taskId"])
    ddb = get_dynamodb_client(client)
    tasks_table = get_table_name("Tasks")
    items_table = get_table_name("Items")
    stats_table = get_table_name("Stats")

    task = get_item(ddb, tasks_table, {"taskId": task_id})
    if not task:
        raise RuntimeError(f"Task {task_id} not found")
    qty = int(task["qty"])
    request_id = str(task["requestId"])
    volunteer = event.get("deliveredBy", task.get("claimedBy"))
    request = get_item(ddb, items_table, {"itemId": request_id})
    if not request or not volunteer or qty < 1 or request["qtyRemaining"] < qty:
        raise ValueError("Invalid delivery")
    remaining = int(request["qtyRemaining"]) - qty

    ddb.transact_write_items(
        TransactItems=[
            {
                "Update": {
                    "TableName": tasks_table,
                    "Key": {"taskId": {"S": task_id}},
                    "UpdateExpression": "SET #status = :delivered, updatedAt = :now, #v = #v + :one",
                    "ConditionExpression": "#status = :picked_up AND claimedBy = :vol",
                    "ExpressionAttributeNames": {"#status": "status", "#v": "version"},
                    "ExpressionAttributeValues": {
                        ":delivered": {"S": "delivered"},
                        ":vol": {"S": volunteer},
                        ":one": {"N": "1"},
                        ":picked_up": {"S": "picked_up"},
                        ":now": {"S": _now_iso()},
                    },
                }
            },
            {
                "Update": {
                    "TableName": items_table,
                    "Key": {"itemId": {"S": request_id}},
                    "UpdateExpression": "SET qtyRemaining = :left, #status = :next, #v = #v + :one",
                    "ConditionExpression": "qtyRemaining = :before AND #status IN (:open, :partial)",
                    "ExpressionAttributeNames": {"#status": "status", "#v": "version"},
                    "ExpressionAttributeValues": {
                        ":left": {"N": str(remaining)},
                        ":before": {"N": str(request["qtyRemaining"])},
                        ":next": {"S": "fulfilled" if remaining == 0 else "partially_assigned"},
                        ":open": {"S": "open"},
                        ":partial": {"S": "partially_assigned"},
                        ":one": {"N": "1"},
                    },
                }
            },
            *[
                {
                    "Update": {
                        "TableName": stats_table,
                        "Key": {"counterName": {"S": counter}},
                        "UpdateExpression": "ADD #v :amount",
                        "ExpressionAttributeNames": {"#v": "value"},
                        "ExpressionAttributeValues": {":amount": {"N": str(amount)}},
                    }
                }
                for counter, amount in (("peopleCovered", qty), ("deliveries", 1))
            ],
        ]
    )
    return {"taskId": task_id, "status": "delivered"}


def wf_escalate(
    event: dict[str, Any], _context: Any = None, *, client: Any | None = None
) -> dict[str, Any]:
    task_id = str(event["taskId"])
    ddb = get_dynamodb_client(client)
    ddb.update_item(
        TableName=get_table_name("Tasks"),
        Key={"taskId": {"S": task_id}},
        UpdateExpression="SET #status = :escalated, updatedAt = :now",
        ExpressionAttributeNames={"#status": "status"},
        ExpressionAttributeValues={
            ":escalated": {"S": "escalated"},
            ":now": {"S": _now_iso()},
        },
    )
    return {"taskId": task_id, "status": "escalated"}
