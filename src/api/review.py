"""Coordinator review with conditional writes to prevent stale updates."""

from datetime import datetime

from common.config import get_parser_max_qty, get_table_name
from common.dynamo import get_item, put_item
from common.models import Item
from parser.locations import get_approved_locations

EDITABLE = {
    "type",
    "itemKind",
    "qtyTotal",
    "qtyRemaining",
    "locationId",
    "windowStart",
    "windowEnd",
}


def review(client, item_id, action, body):
    table = get_table_name("Items")
    row = get_item(client, table, {"itemId": item_id})
    if not row:
        return 404, {"error": "not_found"}
    version = int(row["version"])
    if row["status"] != "pending_review" or body.get("version", version) != version:
        return 409, {"error": "conflict"}
    if action == "edit":
        if not body or body.keys() - EDITABLE - {"version"}:
            return 422, {"error": "invalid_fields"}
        for field in ("qtyTotal", "qtyRemaining"):
            if field in body and type(body[field]) is not int:
                return 422, {"error": "invalid_quantity"}
        row.update(body)
        if "qtyTotal" in body:
            row["qtyRemaining"] = body.get("qtyRemaining", body["qtyTotal"])
        if row["qtyRemaining"] != row["qtyTotal"]:
            return 422, {"error": "invalid_quantity"}
        for field in ("windowStart", "windowEnd"):
            value = body.get(field)
            if value is not None and (
                not isinstance(value, str) or datetime.fromisoformat(value).tzinfo is None
            ):
                return 422, {"error": "invalid_window"}
        start, end = row.get("windowStart"), row.get("windowEnd")
        if start and end and datetime.fromisoformat(start) > datetime.fromisoformat(end):
            return 422, {"error": "invalid_window"}
    else:
        row["status"] = "open" if action == "approve" else "rejected"
        row["needsReview"] = False

    item = Item.model_validate(row)
    if action != "reject":
        if not 1 <= item.qtyTotal <= get_parser_max_qty():
            return 422, {"error": "invalid_quantity"}
        if (action == "approve" or item.locationId is not None) and item.locationId not in {
            loc.locationId for loc in get_approved_locations()
        }:
            return 422, {"error": "unknown_location"}
    item.version = version + 1
    row.update(item.model_dump(mode="json"))
    put_item(
        client,
        table,
        row,
        ConditionExpression="#s = :pending AND #v = :version",
        ExpressionAttributeNames={"#s": "status", "#v": "version"},
        ExpressionAttributeValues={
            ":pending": {"S": "pending_review"},
            ":version": {"N": str(version)},
        },
    )
    return 200, item.model_dump(mode="json")
