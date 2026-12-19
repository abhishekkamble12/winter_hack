"""Local deadline processing. Each transition checks the original version and deadline."""

from datetime import UTC, datetime, timedelta

from botocore.exceptions import ClientError

from common.config import LOCAL_ROUNDS, get_table_name, local_timeouts
from common.dynamo import rows_by_status, serialize_item


def deadline(state, now=None):
    return (now or datetime.now(UTC)) + timedelta(seconds=local_timeouts()[state])


def expire_task(client, task, now):
    state = task["status"]
    due = task.get("leaseExpiresAt")
    if state not in local_timeouts() or not due or due == "~" or datetime.fromisoformat(due) > now:
        return False
    attempt = int(task["attempt"])
    retry = state != "picked_up" and attempt < len(LOCAL_ROUNDS)
    updated = dict(task)
    updated.update(
        status="offered" if retry else "escalated",
        attempt=attempt + int(retry),
        offeredTo=list(LOCAL_ROUNDS[attempt]) if retry else [],
        leaseExpiresAt=deadline("offered", now).isoformat() if retry else "~",
        version=task["version"] + 1,
        updatedAt=now.isoformat(),
        timeoutReason={"claimed": "pickup", "offered": "claim", "picked_up": "delivery"}[state],
    )
    if state == "claimed":
        updated.pop("claimedBy", None)
    writes = [
        {
            "Put": {
                "TableName": get_table_name("Tasks"),
                "Item": serialize_item(updated),
                "ConditionExpression": "#s = :state AND #v = :version AND leaseExpiresAt = :due",
                "ExpressionAttributeNames": {"#s": "status", "#v": "version"},
                "ExpressionAttributeValues": serialize_item(
                    {":state": state, ":version": task["version"], ":due": due}
                ),
            }
        }
    ]
    if state == "claimed" and retry:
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
    try:
        client.transact_write_items(TransactItems=writes)
    except ClientError as exc:
        if any(
            r.get("Code") == "ConditionalCheckFailed"
            for r in exc.response.get("CancellationReasons", [])
        ):
            return False
        raise
    return True


def process_deadlines(client, now=None):
    now = now or datetime.now(UTC)
    for state in local_timeouts():
        tasks = rows_by_status(client, get_table_name("Tasks"), "status-lease-index", state)
        for task in list(tasks):
            expire_task(client, task, now)
