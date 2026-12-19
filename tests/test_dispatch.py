"""Tests for POST /tasks/{taskId}/dispatch."""

from __future__ import annotations

import os
from typing import Any
from unittest.mock import MagicMock

import boto3
import pytest
from moto import mock_aws

from api.dispatch import dispatch_task
from common.dynamo import get_item, put_item


@pytest.fixture
def ddb_env() -> Any:
    with mock_aws():
        os.environ["AWS_REGION"] = "ap-south-1"
        os.environ["TABLE_PREFIX"] = "blanket-run-disp"
        os.environ["STATE_MACHINE_ARN"] = (
            "arn:aws:states:ap-south-1:123456789012:stateMachine:blanket"
        )
        client = boto3.client("dynamodb", region_name="ap-south-1")
        client.create_table(
            TableName="blanket-run-disp-Items",
            KeySchema=[{"AttributeName": "itemId", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "itemId", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
        client.create_table(
            TableName="blanket-run-disp-Tasks",
            KeySchema=[{"AttributeName": "taskId", "KeyType": "HASH"}],
            AttributeDefinitions=[
                {"AttributeName": key, "AttributeType": "S"} for key in ("taskId", "requestId")
            ],
            GlobalSecondaryIndexes=[
                {
                    "IndexName": "request-id-index",
                    "KeySchema": [{"AttributeName": "requestId", "KeyType": "HASH"}],
                    "Projection": {"ProjectionType": "ALL"},
                }
            ],
            BillingMode="PAY_PER_REQUEST",
        )
        put_item(
            client,
            "blanket-run-disp-Items",
            {
                "itemId": "it_req_1",
                "type": "request",
                "qtyRemaining": 20,
                "status": "open",
                "version": 1,
            },
        )
        yield client


def test_dispatch_reserves_offer_qty_starts_sfn_and_blocks_double_dispatch(ddb_env: Any) -> None:
    put_item(
        ddb_env,
        "blanket-run-disp-Items",
        {
            "itemId": "it_off_1",
            "type": "offer",
            "itemKind": "blanket",
            "qtyTotal": 30,
            "qtyRemaining": 30,
            "status": "open",
            "version": 1,
        },
    )
    put_item(
        ddb_env,
        "blanket-run-disp-Tasks",
        {
            "taskId": "tk_1",
            "offerId": "it_off_1",
            "requestId": "it_req_1",
            "qty": 20,
            "status": "proposed",
            "attempt": 0,
            "version": 1,
        },
    )
    sfn = MagicMock()
    status, body = dispatch_task("tk_1", client=ddb_env, sfn_client=sfn)
    assert status == 200
    assert body["status"] == "offered"
    sfn.start_execution.assert_called_once()

    offer = get_item(ddb_env, "blanket-run-disp-Items", {"itemId": "it_off_1"})
    assert offer is not None
    assert offer["qtyRemaining"] == 10
    assert offer["status"] == "partially_assigned"

    # Second dispatch returns 409
    status2, _ = dispatch_task("tk_1", client=ddb_env, sfn_client=sfn)
    assert status2 == 409


def test_failed_workflow_start_releases_reservation(ddb_env):
    from botocore.exceptions import ClientError

    put_item(
        ddb_env,
        "blanket-run-disp-Items",
        {"itemId": "o", "qtyTotal": 5, "qtyRemaining": 5, "status": "open", "version": 1},
    )
    put_item(
        ddb_env,
        "blanket-run-disp-Tasks",
        {
            "taskId": "t",
            "offerId": "o",
            "requestId": "it_req_1",
            "qty": 5,
            "status": "proposed",
            "version": 1,
        },
    )
    sfn = MagicMock()
    sfn.start_execution.side_effect = ClientError(
        {"Error": {"Code": "AccessDeniedException"}}, "StartExecution"
    )
    assert dispatch_task("t", client=ddb_env, sfn_client=sfn)[0] == 503
    assert get_item(ddb_env, "blanket-run-disp-Items", {"itemId": "o"})["qtyRemaining"] == 5
    assert get_item(ddb_env, "blanket-run-disp-Tasks", {"taskId": "t"})["status"] == "cancelled"
    assert get_item(ddb_env, "blanket-run-disp-Items", {"itemId": "it_req_1"})["qtyReserved"] == 0


def test_competing_dispatch_rolls_back_even_with_stale_read(ddb_env, monkeypatch):
    from api.tasks import cancel_task

    items, tasks = "blanket-run-disp-Items", "blanket-run-disp-Tasks"
    request = {"itemId": "it_req_1"}
    stale = get_item(ddb_env, items, request)
    for name in ("a", "b"):
        put_item(
            ddb_env,
            items,
            {"itemId": name, "qtyTotal": 15, "qtyRemaining": 15, "status": "open", "version": 1},
        )
        put_item(
            ddb_env,
            tasks,
            {
                "taskId": name,
                "offerId": name,
                "requestId": "it_req_1",
                "qty": 15,
                "status": "proposed",
                "version": 1,
            },
        )
    sfn = MagicMock()
    assert dispatch_task("a", client=ddb_env, sfn_client=sfn)[0] == 200
    with monkeypatch.context() as patch:
        patch.setattr(
            "api.dispatch.get_item",
            lambda db, table, key: stale if key == request else get_item(db, table, key),
        )
        assert dispatch_task("b", client=ddb_env, sfn_client=sfn)[0] == 409
    sfn.start_execution.assert_called_once()
    assert get_item(ddb_env, items, request)["qtyReserved"] == 15
    assert get_item(ddb_env, items, {"itemId": "b"})["qtyRemaining"] == 15
    assert get_item(ddb_env, tasks, {"taskId": "b"})["status"] == "proposed"
    assert cancel_task(ddb_env, "a")[0] == 200
    assert dispatch_task("b", client=ddb_env, sfn_client=sfn)[0] == 200


def test_pre_counter_delivery_blocks_new_reservations(ddb_env):
    put_item(
        ddb_env,
        "blanket-run-disp-Items",
        {"itemId": "o", "qtyTotal": 5, "qtyRemaining": 5, "status": "open", "version": 1},
    )
    for state in ("picked_up", "proposed"):
        put_item(
            ddb_env,
            "blanket-run-disp-Tasks",
            {
                "taskId": state,
                "offerId": "o",
                "requestId": "it_req_1",
                "qty": 5,
                "status": state,
                "version": 1,
            },
        )
    sfn = MagicMock()
    assert dispatch_task("proposed", client=ddb_env, sfn_client=sfn) == (
        409,
        {"error": "legacy_delivery_pending"},
    )
    sfn.start_execution.assert_not_called()
