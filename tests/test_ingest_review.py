"""End-to-end API tests for POST /ingest and /items/{itemId}/{approve,reject,edit}."""

from __future__ import annotations

import json
import os
from typing import Any

import boto3
import pytest
from moto import mock_aws

from api.handler import lambda_handler

TEST_KEY = "test-coordinator-key"


@pytest.fixture
def ddb_env() -> Any:
    with mock_aws():
        os.environ["AWS_REGION"] = "ap-south-1"
        os.environ["TABLE_PREFIX"] = "blanket-run-test"
        os.environ["COORDINATOR_KEY"] = TEST_KEY
        client = boto3.client("dynamodb", region_name="ap-south-1")
        client.create_table(
            TableName="blanket-run-test-Items",
            KeySchema=[{"AttributeName": "itemId", "KeyType": "HASH"}],
            AttributeDefinitions=[
                {"AttributeName": "itemId", "AttributeType": "S"},
                {"AttributeName": "status", "AttributeType": "S"},
                {"AttributeName": "windowEnd", "AttributeType": "S"},
            ],
            GlobalSecondaryIndexes=[
                {
                    "IndexName": "status-window-index",
                    "KeySchema": [
                        {"AttributeName": "status", "KeyType": "HASH"},
                        {"AttributeName": "windowEnd", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                }
            ],
            BillingMode="PAY_PER_REQUEST",
        )
        yield client


def _headers() -> dict[str, str]:
    return {"X-Coordinator-Key": TEST_KEY, "Content-Type": "application/json"}


def test_ingest_stores_pending_review_and_approve_moves_to_open(ddb_env: Any) -> None:
    ingest_res = lambda_handler(
        {
            "routeKey": "POST /ingest",
            "headers": _headers(),
            "body": json.dumps({"text": "30 blankets at Sector 4 Community Hall, free till 8pm"}),
        },
        None,
    )
    assert ingest_res["statusCode"] == 200
    body = json.loads(ingest_res["body"])
    assert body["parser"] == "rule-based-fallback"
    assert len(body["items"]) == 1
    item = body["items"][0]
    assert item["status"] == "pending_review"
    assert item["locationId"] == "loc_sector4_hall"
    assert item["needsReview"] is True  # fallback confidence (0.5) < 0.8 threshold

    approve_res = lambda_handler(
        {
            "routeKey": "POST /items/{itemId}/approve",
            "headers": _headers(),
            "pathParameters": {"itemId": item["itemId"]},
        },
        None,
    )
    assert approve_res["statusCode"] == 200

    stored = ddb_env.get_item(
        TableName="blanket-run-test-Items",
        Key={"itemId": {"S": item["itemId"]}},
    )["Item"]
    assert stored["status"]["S"] == "open"


def test_ingest_unknown_location_cannot_approve_until_edited_and_reject_works(ddb_env: Any) -> None:
    ingest_res = lambda_handler(
        {
            "routeKey": "POST /ingest",
            "headers": _headers(),
            "body": json.dumps({"text": "15 blankets at Mystery Corner"}),
        },
        None,
    )
    assert ingest_res["statusCode"] == 200
    item = json.loads(ingest_res["body"])["items"][0]
    assert item["locationId"] is None
    assert item["needsReview"] is True

    # Approve must fail without locationId
    blocked_approve = lambda_handler(
        {
            "routeKey": "POST /items/{itemId}/approve",
            "headers": _headers(),
            "pathParameters": {"itemId": item["itemId"]},
        },
        None,
    )
    assert blocked_approve["statusCode"] in (409, 422)

    # Reject succeeds
    reject_res = lambda_handler(
        {
            "routeKey": "POST /items/{itemId}/reject",
            "headers": _headers(),
            "pathParameters": {"itemId": item["itemId"]},
        },
        None,
    )
    assert reject_res["statusCode"] == 200
    stored = ddb_env.get_item(
        TableName="blanket-run-test-Items",
        Key={"itemId": {"S": item["itemId"]}},
    )["Item"]
    assert stored["status"]["S"] == "rejected"
