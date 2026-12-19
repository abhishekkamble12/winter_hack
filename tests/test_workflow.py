"""Tests for Step Functions workflow handlers and DEMO_SPEED config."""

from __future__ import annotations

import os
from typing import Any

import boto3
import pytest
from moto import mock_aws

from common.dynamo import get_item, put_item
from workflow.handlers import (
    wf_delivery,
    wf_escalate,
    wf_finalize,
    wf_init,
    wf_offer,
    wf_pickup,
    wf_release,
    wf_widen,
)


@pytest.fixture
def ddb_env() -> Any:
    with mock_aws():
        os.environ["AWS_REGION"] = "ap-south-1"
        os.environ["TABLE_PREFIX"] = "blanket-run-wf"
        client = boto3.client("dynamodb", region_name="ap-south-1")
        client.create_table(
            TableName="blanket-run-wf-Tasks",
            KeySchema=[{"AttributeName": "taskId", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "taskId", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
        client.create_table(
            TableName="blanket-run-wf-Items",
            KeySchema=[{"AttributeName": "itemId", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "itemId", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
        client.create_table(
            TableName="blanket-run-wf-Stats",
            KeySchema=[{"AttributeName": "counterName", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "counterName", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
        yield client


def test_claim_timeout_widens_then_escalates(ddb_env: Any) -> None:
    put_item(
        ddb_env,
        "blanket-run-wf-Tasks",
        {
            "taskId": "tk_w1",
            "offerId": "it_o1",
            "requestId": "it_r1",
            "qty": 10,
            "status": "offered",
            "attempt": 1,
            "tokens": {},
            "version": 1,
        },
    )
    init_res = wf_init({"taskId": "tk_w1"}, client=ddb_env)
    assert init_res["attempt"] == 1

    wf_offer({"taskId": "tk_w1", "taskToken": "tok_claim_1"}, client=ddb_env)
    widen_res = wf_widen({"taskId": "tk_w1"}, client=ddb_env)
    assert widen_res["attempt"] == 2

    esc_res = wf_escalate({"taskId": "tk_w1"}, client=ddb_env)
    assert esc_res["status"] == "escalated"


def test_pickup_timeout_releases_and_increments_auto_reassigned(ddb_env: Any) -> None:
    put_item(
        ddb_env,
        "blanket-run-wf-Tasks",
        {
            "taskId": "tk_w2",
            "offerId": "it_o1",
            "requestId": "it_r1",
            "qty": 10,
            "status": "claimed",
            "claimedBy": "vol_1",
            "attempt": 1,
            "tokens": {},
            "version": 2,
        },
    )
    wf_pickup({"taskId": "tk_w2", "taskToken": "tok_pick_1"}, client=ddb_env)
    rel_res = wf_release({"taskId": "tk_w2"}, client=ddb_env)
    assert rel_res["status"] == "reassigning"

    stats = get_item(ddb_env, "blanket-run-wf-Stats", {"counterName": "autoReassigned"})
    assert stats is not None
    assert stats["value"] == 1


def test_delivery_finalize_updates_task_request_and_counters(ddb_env: Any) -> None:
    put_item(
        ddb_env,
        "blanket-run-wf-Items",
        {
            "itemId": "it_r2",
            "type": "request",
            "itemKind": "blanket",
            "qtyTotal": 20,
            "qtyRemaining": 20,
            "status": "open",
            "version": 1,
        },
    )
    put_item(
        ddb_env,
        "blanket-run-wf-Tasks",
        {
            "taskId": "tk_w3",
            "offerId": "it_o2",
            "requestId": "it_r2",
            "qty": 15,
            "status": "picked_up",
            "claimedBy": "vol_2",
            "attempt": 1,
            "tokens": {},
            "version": 3,
        },
    )
    wf_delivery({"taskId": "tk_w3", "taskToken": "tok_del_1"}, client=ddb_env)
    fin_res = wf_finalize({"taskId": "tk_w3"}, client=ddb_env)
    assert fin_res["status"] == "delivered"

    req = get_item(ddb_env, "blanket-run-wf-Items", {"itemId": "it_r2"})
    assert req is not None
    assert req["qtyRemaining"] == 5

    stats = get_item(ddb_env, "blanket-run-wf-Stats", {"counterName": "peopleCovered"})
    assert stats is not None
    assert stats["value"] == 15
    deliveries = get_item(ddb_env, "blanket-run-wf-Stats", {"counterName": "deliveries"})
    assert deliveries["value"] == 1
