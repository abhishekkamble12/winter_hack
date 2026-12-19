"""Reserve supply and demand together before starting a delivery workflow."""

from __future__ import annotations

import json
import os
from typing import Any

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from api.tasks import cancel_task
from common.config import LOCAL_ROUNDS, get_table_name
from common.dynamo import deserialize_item, get_dynamodb_client, get_item, serialize_item
from workflow.local import deadline


def _has_legacy_delivery(ddb, table, request_id):
    # Older tasks did not reserve demand. Let those finish or be cancelled first.
    pages = ddb.get_paginator("query").paginate(
        TableName=table,
        IndexName="request-id-index",
        KeyConditionExpression="requestId = :id",
        ExpressionAttributeValues=serialize_item({":id": request_id}),
    )
    for page in pages:
        for raw in page["Items"]:
            task = deserialize_item(raw)
            if task["status"] not in {"proposed", "cancelled", "delivered"} and not task.get(
                "demandReserved"
            ):
                return True
    return False


def dispatch_task(
    task_id: str,
    *,
    client: Any | None = None,
    sfn_client: Any | None = None,
) -> tuple[int, dict[str, Any]]:
    """Atomically reserve both parents and move the proposal to offered."""
    ddb = get_dynamodb_client(client)
    tasks_table = get_table_name("Tasks")
    items_table = get_table_name("Items")

    task = get_item(ddb, tasks_table, {"taskId": task_id})
    if not task:
        return 404, {"error": "not_found"}
    if task.get("status") != "proposed":
        return 409, {"error": "conflict"}

    offer_id = str(task["offerId"])
    qty = int(task["qty"])
    offer = get_item(ddb, items_table, {"itemId": offer_id})
    if qty < 1 or not offer or int(offer.get("qtyRemaining", 0)) < qty:
        return 409, {"error": "insufficient_quantity"}

    request_id = task["requestId"]
    request = get_item(ddb, items_table, {"itemId": request_id})
    if not request or request["qtyRemaining"] - request.get("qtyReserved", 0) < qty:
        return 409, {"error": "insufficient_quantity"}
    if "qtyReserved" not in request and _has_legacy_delivery(ddb, tasks_table, request_id):
        return 409, {"error": "legacy_delivery_pending"}

    new_remaining = int(offer["qtyRemaining"]) - qty
    new_offer_status = "fulfilled" if new_remaining == 0 else "partially_assigned"

    local = os.getenv("LOCAL_SIMULATION") == "1"
    state_machine_arn = os.environ.get("STATE_MACHINE_ARN", "").strip()
    if not local and not state_machine_arn:
        return 503, {"error": "workflow_unconfigured"}
    timing = ", leaseExpiresAt = :due, offeredTo = :group" if local else ""
    values = (
        {
            ":due": {"S": deadline("offered").isoformat()},
            ":group": {"L": [{"S": v} for v in LOCAL_ROUNDS[0]]},
        }
        if local
        else {}
    )
    try:
        ddb.transact_write_items(
            TransactItems=[
                {
                    "Update": {
                        "TableName": tasks_table,
                        "Key": {"taskId": {"S": task_id}},
                        "UpdateExpression": (
                            "SET #status = :offered, attempt = :one, #version = #version + :one, "
                            "demandReserved = :yes" + timing
                        ),
                        "ConditionExpression": "#status = :proposed AND #version = :expected",
                        "ExpressionAttributeNames": {
                            "#status": "status",
                            "#version": "version",
                        },
                        "ExpressionAttributeValues": {
                            **values,
                            ":yes": {"BOOL": True},
                            ":expected": {"N": str(task["version"])},
                            ":offered": {"S": "offered"},
                            ":proposed": {"S": "proposed"},
                            ":one": {"N": "1"},
                        },
                    }
                },
                {
                    "Update": {
                        "TableName": items_table,
                        "Key": {"itemId": {"S": offer_id}},
                        "UpdateExpression": (
                            "SET qtyRemaining = qtyRemaining - :qty, "
                            "#status = :new_status, #version = #version + :one"
                        ),
                        "ConditionExpression": "qtyRemaining = :before AND #status IN (:open, :partial)",
                        "ExpressionAttributeNames": {
                            "#status": "status",
                            "#version": "version",
                        },
                        "ExpressionAttributeValues": {
                            ":qty": {"N": str(qty)},
                            ":before": {"N": str(offer["qtyRemaining"])},
                            ":open": {"S": "open"},
                            ":partial": {"S": "partially_assigned"},
                            ":new_status": {"S": new_offer_status},
                            ":one": {"N": "1"},
                        },
                    }
                },
                {
                    "Update": {
                        "TableName": items_table,
                        "Key": serialize_item({"itemId": request_id}),
                        "UpdateExpression": (
                            "SET qtyReserved = if_not_exists(qtyReserved, :zero) + :qty, "
                            "#v = #v + :one"
                        ),
                        "ConditionExpression": (
                            "#v = :version AND #s IN (:open, :partial) AND #t = :request "
                            "AND qtyRemaining = :before AND "
                            "(attribute_not_exists(qtyReserved) OR qtyReserved <= :limit)"
                        ),
                        "ExpressionAttributeNames": {"#v": "version", "#s": "status", "#t": "type"},
                        "ExpressionAttributeValues": serialize_item(
                            {
                                ":version": request["version"],
                                ":before": request["qtyRemaining"],
                                ":limit": request["qtyRemaining"] - qty,
                                ":qty": qty,
                                ":zero": 0,
                                ":one": 1,
                                ":open": "open",
                                ":partial": "partially_assigned",
                                ":request": "request",
                            }
                        ),
                    }
                },
            ]
        )
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") == "TransactionCanceledException":
            return 409, {"error": "conflict"}
        raise

    if state_machine_arn and not local:
        sfn = sfn_client or boto3.client("stepfunctions", region_name=os.environ.get("AWS_REGION"))
        try:
            sfn.start_execution(
                stateMachineArn=state_machine_arn,
                name=f"{task_id}-1",
                input=json.dumps({"taskId": task_id, "attempt": 1}),
            )
        except (ClientError, BotoCoreError):
            # Do not leave stock stranded. Cancellation checks the status/version
            # again in case a lost response hid an already accepted execution.
            cancel_task(ddb, task_id)
            return 503, {"error": "workflow_start_failed"}
    return 200, {"taskId": task_id, "status": "offered"}
