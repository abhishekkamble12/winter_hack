"""Coordinator cancellation and local volunteer actions."""

from datetime import UTC, datetime

from common.claim import claim_task
from common.config import LOCAL_ROUNDS, get_table_name
from common.dynamo import CLEAR_CALLBACKS, get_item, serialize_item
from workflow.handlers import wf_finalize
from workflow.local import deadline, expire_task

LOCAL_VOLUNTEERS = sum(LOCAL_ROUNDS, ())


def cancel_task(client, task_id):
    table = get_table_name("Tasks")
    task = get_item(client, table, {"taskId": task_id})
    if not task:
        return 404, {"error": "not_found"}
    status = task["status"]
    if status == "escalated" and task.get("timeoutReason") == "delivery":
        return 409, {"error": "already_picked_up"}
    if status not in {"proposed", "offered", "escalated"}:
        return 409, {"error": "cannot_cancel"}
    writes = [
        {
            "Update": {
                "TableName": table,
                "Key": serialize_item({"taskId": task_id}),
                "UpdateExpression": "SET #s = :cancelled, #v = #v + :one, updatedAt = :now"
                + CLEAR_CALLBACKS,
                "ConditionExpression": "#s = :previous AND #v = :version",
                "ExpressionAttributeNames": {"#s": "status", "#v": "version"},
                "ExpressionAttributeValues": serialize_item(
                    {
                        ":cancelled": "cancelled",
                        ":previous": status,
                        ":version": task["version"],
                        ":one": 1,
                        ":now": datetime.now(UTC).isoformat(),
                    }
                ),
            }
        }
    ]
    if status != "proposed":
        items = get_table_name("Items")
        key = {"itemId": task["offerId"]}
        offer = get_item(client, items, key)
        if not offer or offer["qtyRemaining"] + task["qty"] > offer["qtyTotal"]:
            return 409, {"error": "invalid_reservation"}
        restored = offer["qtyRemaining"] + task["qty"]
        writes.append(
            {
                "Update": {
                    "TableName": items,
                    "Key": serialize_item(key),
                    "UpdateExpression": "SET qtyRemaining = :restored, #s = :state, #v = #v + :one",
                    "ConditionExpression": "#v = :version AND qtyRemaining = :before",
                    "ExpressionAttributeNames": {"#s": "status", "#v": "version"},
                    "ExpressionAttributeValues": serialize_item(
                        {
                            ":restored": restored,
                            ":state": "open"
                            if restored == offer["qtyTotal"]
                            else "partially_assigned",
                            ":version": offer["version"],
                            ":before": offer["qtyRemaining"],
                            ":one": 1,
                        }
                    ),
                }
            }
        )
        if task.get("demandReserved"):
            writes.append(
                {
                    "Update": {
                        "TableName": items,
                        "Key": serialize_item({"itemId": task["requestId"]}),
                        "UpdateExpression": "SET qtyReserved = qtyReserved - :qty, #v = #v + :one",
                        "ConditionExpression": "qtyReserved >= :qty",
                        "ExpressionAttributeNames": {"#v": "version"},
                        "ExpressionAttributeValues": serialize_item(
                            {":qty": task["qty"], ":one": 1}
                        ),
                    }
                }
            )
    client.transact_write_items(TransactItems=writes)
    return 200, {"taskId": task_id, "status": "cancelled"}


def simulate_callback(client, body):
    """Only the local launcher accepts these synthetic volunteer identities."""
    task_id, volunteer, action = body.get("taskId"), body.get("volunteerId"), body.get("action")
    if volunteer not in LOCAL_VOLUNTEERS or not isinstance(task_id, str) or not task_id:
        return 422, {"error": "invalid_volunteer_action"}
    table = get_table_name("Tasks")
    task = get_item(client, table, {"taskId": task_id})
    if not task:
        return 404, {"error": "not_found"}
    if expire_task(client, task, datetime.now(UTC)):
        return 409, {"error": "expired"}
    if action == "claim":
        if task.get("offeredTo") and volunteer not in task["offeredTo"]:
            return 403, {"error": "not_offered"}
        if task["status"] not in ("offered", "claimed"):
            return 409, {"error": "not_available"}
        if task.get("claimedBy") != volunteer:
            result = claim_task(task_id, volunteer, deadline("claimed"), client=client)
            if not result.success:
                return 409, {"error": "already_taken"}
        return 200, {"taskId": task_id, "status": "claimed"}
    if task.get("claimedBy") != volunteer:
        return 403, {"error": "not_assigned"}
    if action == "pickup":
        client.update_item(
            TableName=table,
            Key=serialize_item({"taskId": task_id}),
            UpdateExpression="SET #s = :picked, leaseExpiresAt = :due, #v = #v + :one, updatedAt = :now",
            ConditionExpression="#s = :claimed AND claimedBy = :vol",
            ExpressionAttributeNames={"#s": "status", "#v": "version"},
            ExpressionAttributeValues=serialize_item(
                {
                    ":due": deadline("picked_up").isoformat(),
                    ":picked": "picked_up",
                    ":claimed": "claimed",
                    ":vol": volunteer,
                    ":one": 1,
                    ":now": datetime.now(UTC).isoformat(),
                }
            ),
        )
        return 200, {"taskId": task_id, "status": "picked_up"}
    if action == "delivery":
        if task["status"] != "picked_up":
            return 409, {"error": "not_in_transit"}
        return 200, wf_finalize({"taskId": task_id, "deliveredBy": volunteer}, client=client)
    return 422, {"error": "invalid_volunteer_action"}
