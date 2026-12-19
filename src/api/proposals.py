"""Edit only uncommitted proposals. The local launcher serializes coordinator writes."""

from datetime import UTC, datetime

from api.match import _overlap
from common.config import get_table_name
from common.dynamo import get_item, put_item, rows_by_status
from common.models import TaskBoardEntry


def edit_proposal(client, task_id, body):
    tasks = get_table_name("Tasks")
    task = get_item(client, tasks, {"taskId": task_id})
    if not task:
        return 404, {"error": "not_found"}
    version = task["version"]
    if task["status"] != "proposed" or body.get("version", version) != version:
        return 409, {"error": "conflict"}
    fields = {"qty", "offerId", "requestId"}
    if not fields.intersection(body) or body.keys() - fields - {"version"}:
        return 422, {"error": "invalid_fields"}
    qty = body.get("qty", int(task["qty"]))
    if type(qty) is not int or qty < 1:
        return 422, {"error": "invalid_quantity"}
    task.update(body)
    parents = []
    for kind in ("offer", "request"):
        key = task[kind + "Id"]
        if not isinstance(key, str) or not key:
            return 422, {"error": "invalid_parent"}
        row = get_item(client, get_table_name("Items"), {"itemId": key})
        if not row or row["type"] != kind or row["status"] not in ("open", "partially_assigned"):
            return 422, {"error": "invalid_parent"}
        parents.append(row)
    offer, request = parents
    if offer["itemKind"] != request["itemKind"] or not _overlap(offer, request):
        return 422, {"error": "incompatible_items"}
    supply, demand = offer["qtyRemaining"], request["qtyRemaining"]
    demand -= request.get("qtyReserved", 0)
    for state in ("proposed", "offered", "claimed", "picked_up", "reassigning", "escalated"):
        for other in rows_by_status(client, tasks, "status-lease-index", state):
            if other["taskId"] == task_id:
                continue
            if state == "proposed" and other["offerId"] == task["offerId"]:
                supply -= other["qty"]
            if other["requestId"] == task["requestId"] and not other.get("demandReserved"):
                demand -= other["qty"]
    if qty > min(supply, demand):
        return 422, {"error": "insufficient_quantity"}
    task.update(
        version=version + 1, itemKind=offer["itemKind"], updatedAt=datetime.now(UTC).isoformat()
    )
    put_item(
        client,
        tasks,
        task,
        ConditionExpression="#s = :s AND #v = :v",
        ExpressionAttributeNames={"#s": "status", "#v": "version"},
        ExpressionAttributeValues={":s": {"S": "proposed"}, ":v": {"N": str(version)}},
    )
    return 200, TaskBoardEntry.model_validate(task).model_dump(mode="json")
