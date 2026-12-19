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
            AttributeDefinitions=[{"AttributeName": "taskId", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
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
        {"taskId": "t", "offerId": "o", "qty": 5, "status": "proposed", "version": 1},
    )
    sfn = MagicMock()
    sfn.start_execution.side_effect = ClientError(
        {"Error": {"Code": "AccessDeniedException"}}, "StartExecution"
    )
    assert dispatch_task("t", client=ddb_env, sfn_client=sfn)[0] == 503
    assert get_item(ddb_env, "blanket-run-disp-Items", {"itemId": "o"})["qtyRemaining"] == 5
    assert get_item(ddb_env, "blanket-run-disp-Tasks", {"taskId": "t"})["status"] == "cancelled"
