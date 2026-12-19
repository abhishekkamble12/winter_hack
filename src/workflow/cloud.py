"""Standard workflow router. DynamoDB is authoritative even if a callback times out."""

import secrets
from datetime import UTC, datetime, timedelta

from api.match import _haversine_km
from common.config import get_table_name, local_timeouts
from common.dynamo import deserialize_item, get_dynamodb_client, get_item, serialize_item
from parser.locations import get_approved_locations
from telegram.bot import send
from workflow.handlers import wf_finalize

PHASES = {"offered": "claim", "claimed": "pickup", "picked_up": "delivery"}


def recipients(db, task, origin):
    if not origin:
        return []
    areas = [a for a in get_approved_locations() if a.kind == "area"]
    areas.sort(key=lambda a: (_haversine_km(origin.lat, origin.lon, a.lat, a.lon), a.locationId))
    prior = set(task.get("previousOffers", []))
    selected = []
    for area in areas:
        pages = db.get_paginator("query").paginate(
            TableName=get_table_name("Volunteers"),
            IndexName="area-index",
            KeyConditionExpression="areaId = :area",
            ExpressionAttributeValues=serialize_item({":area": area.locationId}),
        )
        for page in pages:
            for raw in page["Items"]:
                row = deserialize_item(raw)
                if row.get("active") and row["volunteerId"] not in prior:
                    current = get_item(
                        db, get_table_name("Volunteers"), {"volunteerId": row["volunteerId"]}
                    )
                    if (
                        not current
                        or not current.get("active")
                        or current.get("areaId") != area.locationId
                    ):
                        continue
                    selected.append(row["volunteerId"])
                    if len(selected) == 3:
                        return selected
    return selected


def write(db, task, changes, count=False):
    updated = {
        **task,
        **changes,
        "version": task["version"] + 1,
        "updatedAt": datetime.now(UTC).isoformat(),
    }
    writes = [
        {
            "Put": {
                "TableName": get_table_name("Tasks"),
                "Item": serialize_item(updated),
                "ConditionExpression": "#v = :v AND #s = :s",
                "ExpressionAttributeNames": {"#v": "version", "#s": "status"},
                "ExpressionAttributeValues": serialize_item(
                    {":v": task["version"], ":s": task["status"]}
                ),
            }
        }
    ]
    if count:
        writes.append(
            {
                "Update": {
                    "TableName": get_table_name("Stats"),
                    "Key": serialize_item({"counterName": "autoReassigned"}),
                    "UpdateExpression": "ADD #v :one",
                    "ExpressionAttributeNames": {"#v": "value"},
                    "ExpressionAttributeValues": serialize_item({":one": 1}),
                }
            }
        )
    db.transact_write_items(TransactItems=writes)
    return updated


def notify(db, task, phase, token):
    locations = {a.locationId: a for a in get_approved_locations()}

    def place(field):
        item = get_item(db, get_table_name("Items"), {"itemId": task[field]})
        return locations.get(item["locationId"]) if item else None

    origin, destination = place("offerId"), place("requestId")
    if not origin or not destination:
        raise ValueError("Unknown task location")
    users = recipients(db, task, origin) if phase == "claim" else [task["claimedBy"]]
    nonce = secrets.token_hex(6)
    seconds = local_timeouts()[task["status"]]
    due = (datetime.now(UTC) + timedelta(seconds=seconds)).isoformat()
    changes = {"tokens": {phase: token}, "nonce": nonce, "leaseExpiresAt": due}
    if phase == "claim":
        changes["offeredTo"] = users
    write(db, task, changes)
    text = f"{task['qty']} {task['itemKind']}(s) from {origin.name} to {destination.name}."
    actions = {
        "claim": [("Claim", "claim")],
        "pickup": [("Confirm pickup", "pickup")],
        "delivery": [("Delivered", "delivery")],
    }
    buttons = [(label, f"v1|{action}|{task['taskId']}|{nonce}") for label, action in actions[phase]]
    sent = 0
    for user in users:
        try:
            if phase == "pickup":
                send(
                    user,
                    "If you need to give up this task, request a release below.",
                    [("Request release", f"v1|cant|{task['taskId']}|{nonce}")],
                )
            send(user, text, buttons)
            sent += 1
        except RuntimeError:
            # A blocked chat must not prevent other volunteers receiving the offer.
            continue
    return {"sentTo": sent}


def advance(db, task, phase):
    state = task["status"]
    if state == "picked_up" and task.get("deliveryConfirmed"):
        wf_finalize({"taskId": task["taskId"], "deliveredBy": task["claimedBy"]}, client=db)
        return "done"
    # When the webhook already advanced the row, a lost acknowledgement must not undo it.
    if phase and PHASES.get(state) == phase:
        retry = phase != "delivery" and task["attempt"] < 3
        updates = {
            "status": "offered" if retry else "escalated",
            "timeoutReason": phase,
            "attempt": task["attempt"] + int(retry),
            "tokens": {},
            "releaseCode": None,
            "releaseFor": None,
            "lastCallback": None,
            "nonce": None,
            "declined": None,
            "claimNonce": None,
            "leaseExpiresAt": "~",
            "previousOffers": task.get("previousOffers", []) + task.get("offeredTo", []),
            "offeredTo": [],
        }
        if phase == "pickup":
            updates["claimedBy"] = None
        task = write(db, task, updates, count=retry and phase == "pickup")
        state = task["status"]
    return PHASES.get(state, "done")


def escalate(db, task):
    status = task["status"]
    if status in {"delivered", "cancelled", "escalated"}:
        return status
    if status not in {"offered", "claimed", "picked_up", "reassigning"}:
        raise ValueError(f"Cannot escalate Task in {status!r} state")
    write(
        db,
        task,
        {
            "status": "escalated",
            "tokens": None,
            "nonce": None,
            "claimNonce": None,
            "releaseCode": None,
            "releaseFor": None,
            "lastCallback": None,
            "declined": None,
            "deliveryConfirmed": None,
            "leaseExpiresAt": None,
        },
    )
    return "escalated"


def handler(event, context=None, *, client=None):
    db = get_dynamodb_client(client)
    task_id = event["taskId"]
    task = get_item(db, get_table_name("Tasks"), {"taskId": task_id})
    if not task:
        raise ValueError("Unknown task")
    phase = event.get("phase")
    if phase == "escalate":
        return {"taskId": task_id, "status": escalate(db, task)}
    if "taskToken" in event:
        if PHASES.get(task["status"]) != phase:
            raise ValueError("Task state changed")
        return notify(db, task, phase, event["taskToken"])
    # A retried router call must not widen the same round twice.
    if phase == "claim" and task["attempt"] > event.get("attempt", task["attempt"]):
        phase = None
    next_phase = advance(db, task, phase)
    return {
        "taskId": task_id,
        "phase": next_phase,
        "timeouts": local_timeouts(),
        "attempt": int(task["attempt"])
        + int(next_phase == "claim" and phase in ("claim", "pickup")),
    }
