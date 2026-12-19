"""Atomic delivery finalization shared by the cloud workflow and local simulator."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from common.config import get_table_name
from common.dynamo import CLEAR_CALLBACKS, get_dynamodb_client, get_item

IST = timezone(timedelta(hours=5, minutes=30), name="IST")


def _now_iso() -> str:
    return datetime.now(IST).isoformat(timespec="seconds")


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
    release = task.get("demandReserved", False)

    ddb.transact_write_items(
        TransactItems=[
            {
                "Update": {
                    "TableName": tasks_table,
                    "Key": {"taskId": {"S": task_id}},
                    "UpdateExpression": "SET #status = :delivered, updatedAt = :now, #v = #v + :one"
                    + CLEAR_CALLBACKS,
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
                    "UpdateExpression": "SET qtyRemaining = :left, #status = :next, #v = #v + :one"
                    + (", qtyReserved = qtyReserved - :qty" if release else ""),
                    "ConditionExpression": "qtyRemaining = :before AND #status IN (:open, :partial)"
                    + (" AND qtyReserved >= :qty" if release else ""),
                    "ExpressionAttributeNames": {"#status": "status", "#v": "version"},
                    "ExpressionAttributeValues": {
                        ":left": {"N": str(remaining)},
                        **({":qty": {"N": str(qty)}} if release else {}),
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
