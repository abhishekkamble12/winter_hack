"""Moto-backed unit tests for atomic claim and lease-expired release."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import boto3
import pytest
from moto import mock_aws

from common.claim import (
    IllegalTransitionError,
    assert_legal_transition,
    claim_task,
    release_claim,
)
from common.config import get_table_name

TASK_ID = "tk_synthetic_claim"
VOLUNTEER_A = "vol_synthetic_a"
VOLUNTEER_B = "vol_synthetic_b"
NOW = datetime(2026, 12, 17, 16, 0, tzinfo=UTC)


def _iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="seconds")


@pytest.fixture
def ddb(monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "ap-south-1")
    monkeypatch.setenv("TABLE_PREFIX", "test-claim")
    with mock_aws():
        client = boto3.client("dynamodb", region_name="ap-south-1")
        client.create_table(
            TableName=get_table_name("Tasks"),
            BillingMode="PAY_PER_REQUEST",
            AttributeDefinitions=[{"AttributeName": "taskId", "AttributeType": "S"}],
            KeySchema=[{"AttributeName": "taskId", "KeyType": "HASH"}],
        )
        client.create_table(
            TableName=get_table_name("Stats"),
            BillingMode="PAY_PER_REQUEST",
            AttributeDefinitions=[{"AttributeName": "counterName", "AttributeType": "S"}],
            KeySchema=[{"AttributeName": "counterName", "KeyType": "HASH"}],
        )
        yield client


def _put_task(
    client: Any,
    *,
    status: str,
    version: int,
    claimed_by: str | None = None,
    lease_expires_at: datetime | None = None,
) -> None:
    item: dict[str, Any] = {
        "taskId": {"S": TASK_ID},
        "status": {"S": status},
        "version": {"N": str(version)},
    }
    if claimed_by is not None:
        item["claimedBy"] = {"S": claimed_by}
    if lease_expires_at is not None:
        item["leaseExpiresAt"] = {"S": _iso(lease_expires_at)}
    client.put_item(TableName=get_table_name("Tasks"), Item=item)


def _get_task(client: Any) -> dict[str, Any]:
    response = client.get_item(
        TableName=get_table_name("Tasks"),
        Key={"taskId": {"S": TASK_ID}},
    )
    return response["Item"]


def _get_stat(client: Any, counter_name: str) -> int:
    response = client.get_item(
        TableName=get_table_name("Stats"),
        Key={"counterName": {"S": counter_name}},
    )
    return int(response.get("Item", {}).get("value", {}).get("N", "0"))


def test_claim_success_sets_claimed_fields_and_bumps_version_once(ddb: Any) -> None:
    _put_task(ddb, status="offered", version=1)
    lease_expires_at = NOW + timedelta(minutes=10)

    result = claim_task(TASK_ID, VOLUNTEER_A, lease_expires_at, client=ddb)

    assert result.success is True
    assert result.outcome == "claimed"
    assert result.already_taken is False
    task = _get_task(ddb)
    assert task["status"]["S"] == "claimed"
    assert task["claimedBy"]["S"] == VOLUNTEER_A
    assert task["leaseExpiresAt"]["S"] == _iso(lease_expires_at)
    assert task["version"]["N"] == "2"
    assert _get_stat(ddb, "doubleClaimsPrevented") == 0


def test_claim_on_already_claimed_task_is_rejected_counted_and_does_not_mutate(
    ddb: Any,
) -> None:
    original_lease = NOW + timedelta(minutes=10)
    _put_task(
        ddb,
        status="claimed",
        version=2,
        claimed_by=VOLUNTEER_A,
        lease_expires_at=original_lease,
    )

    result = claim_task(TASK_ID, VOLUNTEER_B, NOW + timedelta(minutes=20), client=ddb)

    assert result.success is False
    assert result.outcome == "already_taken"
    assert result.already_taken is True
    task = _get_task(ddb)
    assert task["status"]["S"] == "claimed"
    assert task["claimedBy"]["S"] == VOLUNTEER_A
    assert task["leaseExpiresAt"]["S"] == _iso(original_lease)
    assert task["version"]["N"] == "2"
    assert _get_stat(ddb, "doubleClaimsPrevented") == 1


@pytest.mark.parametrize(
    "wrong_status",
    ["proposed", "picked_up", "delivered", "reassigning", "escalated", "cancelled"],
)
def test_claim_on_wrong_state_is_rejected_without_mutation(ddb: Any, wrong_status: str) -> None:
    _put_task(ddb, status=wrong_status, version=4)

    result = claim_task(TASK_ID, VOLUNTEER_A, NOW + timedelta(minutes=10), client=ddb)

    assert result.success is False
    assert result.outcome == "already_taken"
    task = _get_task(ddb)
    assert task["status"]["S"] == wrong_status
    assert "claimedBy" not in task
    assert "leaseExpiresAt" not in task
    assert task["version"]["N"] == "4"


def test_release_on_lease_expiry_moves_to_reassigning_and_increments_auto_reassigned(
    ddb: Any,
) -> None:
    _put_task(
        ddb,
        status="claimed",
        version=3,
        claimed_by=VOLUNTEER_A,
        lease_expires_at=NOW - timedelta(seconds=1),
    )

    result = release_claim(TASK_ID, VOLUNTEER_A, NOW, client=ddb)

    assert result.success is True
    assert result.outcome == "released"
    task = _get_task(ddb)
    assert task["status"]["S"] == "reassigning"
    assert task["claimedBy"] == {"NULL": True}
    assert task["leaseExpiresAt"] == {"NULL": True}
    assert task["version"]["N"] == "4"
    assert _get_stat(ddb, "autoReassigned") == 1


def test_release_before_lease_expiry_is_rejected_without_counter_change(ddb: Any) -> None:
    _put_task(
        ddb,
        status="claimed",
        version=3,
        claimed_by=VOLUNTEER_A,
        lease_expires_at=NOW + timedelta(seconds=30),
    )

    result = release_claim(TASK_ID, VOLUNTEER_A, NOW, client=ddb)

    assert result.success is False
    assert result.outcome == "not_released"
    task = _get_task(ddb)
    assert task["status"]["S"] == "claimed"
    assert task["claimedBy"]["S"] == VOLUNTEER_A
    assert task["leaseExpiresAt"]["S"] == _iso(NOW + timedelta(seconds=30))
    assert task["version"]["N"] == "3"
    assert _get_stat(ddb, "autoReassigned") == 0


def test_release_by_wrong_volunteer_is_rejected_without_counter_change(ddb: Any) -> None:
    _put_task(
        ddb,
        status="claimed",
        version=3,
        claimed_by=VOLUNTEER_A,
        lease_expires_at=NOW - timedelta(seconds=1),
    )

    result = release_claim(TASK_ID, VOLUNTEER_B, NOW, client=ddb)

    assert result.success is False
    assert result.outcome == "not_released"
    task = _get_task(ddb)
    assert task["status"]["S"] == "claimed"
    assert task["claimedBy"]["S"] == VOLUNTEER_A
    assert task["version"]["N"] == "3"
    assert _get_stat(ddb, "autoReassigned") == 0


def test_illegal_task_transitions_are_rejected_in_code() -> None:
    assert_legal_transition("offered", "claimed")
    assert_legal_transition("claimed", "reassigning")
    with pytest.raises(IllegalTransitionError):
        assert_legal_transition("proposed", "claimed")
    with pytest.raises(IllegalTransitionError):
        assert_legal_transition("delivered", "claimed")
    with pytest.raises(IllegalTransitionError):
        assert_legal_transition("delivered", "reassigning")
