"""Tests for deterministic matching (POST /match/run)."""

from __future__ import annotations

import os
from typing import Any

import boto3
import pytest
from moto import mock_aws

from api.match import run_matching
from common.dynamo import put_item


@pytest.fixture
def ddb_env() -> Any:
    with mock_aws():
        os.environ["AWS_REGION"] = "ap-south-1"
        os.environ["TABLE_PREFIX"] = "blanket-run-match"
        client = boto3.client("dynamodb", region_name="ap-south-1")
        client.create_table(
            TableName="blanket-run-match-Items",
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
        client.create_table(
            TableName="blanket-run-match-Tasks",
            KeySchema=[{"AttributeName": "taskId", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "taskId", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
        yield client


def test_deterministic_matching_splits_across_offers(ddb_env: Any) -> None:
    put_item(
        ddb_env,
        "blanket-run-match-Items",
        {
            "itemId": "it_off_1",
            "type": "offer",
            "itemKind": "blanket",
            "qtyTotal": 15,
            "qtyRemaining": 15,
            "locationId": "loc_sector4_hall",
            "windowEnd": "2026-12-17T22:00:00+05:30",
            "status": "open",
            "version": 1,
        },
    )
    put_item(
        ddb_env,
        "blanket-run-match-Items",
        {
            "itemId": "it_off_2",
            "type": "offer",
            "itemKind": "blanket",
            "qtyTotal": 20,
            "qtyRemaining": 20,
            "locationId": "loc_dadar_station",
            "windowEnd": "2026-12-17T23:00:00+05:30",
            "status": "open",
            "version": 1,
        },
    )
    put_item(
        ddb_env,
        "blanket-run-match-Items",
        {
            "itemId": "it_req_1",
            "type": "request",
            "itemKind": "blanket",
            "qtyTotal": 25,
            "qtyRemaining": 25,
            "locationId": "loc_sector4_hall",
            "windowEnd": "2026-12-17T21:00:00+05:30",
            "status": "open",
            "version": 1,
        },
    )

    result = run_matching(client=ddb_env)
    proposals = result["proposals"]
    assert len(proposals) == 2
    assert proposals[0]["offerId"] == "it_off_1"
    assert proposals[0]["qty"] == 15
    assert proposals[1]["offerId"] == "it_off_2"
    assert proposals[1]["qty"] == 10
    assert proposals[0]["rationale"]["urgencyRank"] == 1
