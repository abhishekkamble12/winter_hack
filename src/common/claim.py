"""Atomic task claim and lease-expired release helpers.

All state changes use a single DynamoDB UpdateItem with a ConditionExpression;
there is no read-then-write and no lock. Counter updates use atomic ADD and run
only on the branch that records the corresponding event.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

import boto3
from botocore.exceptions import ClientError

from common.config import get_table_name


class IllegalTransitionError(ValueError):
    """Raised when code requests a Task status pair outside DATA_MODEL."""


TASK_TRANSITIONS: dict[str, frozenset[str]] = {
    "proposed": frozenset({"offered", "cancelled"}),
    "offered": frozenset({"claimed", "escalated", "cancelled"}),
    "claimed": frozenset({"picked_up", "reassigning", "escalated"}),
    "picked_up": frozenset({"delivered", "escalated"}),
    "reassigning": frozenset({"offered", "escalated"}),
    "escalated": frozenset({"cancelled", "offered"}),
    "delivered": frozenset(),
    "cancelled": frozenset(),
}

CLAIM_FROM = "offered"
CLAIM_TO = "claimed"
RELEASE_FROM = "claimed"
RELEASE_TO = "reassigning"


def assert_legal_transition(from_status: str, to_status: str) -> None:
    """Reject any Task transition not listed in docs/DATA_MODEL.md."""
    if to_status not in TASK_TRANSITIONS.get(from_status, frozenset()):
        raise IllegalTransitionError(
            f"illegal task transition: {from_status!r} -> {to_status!r}"
        )


class ClaimOutcome(StrEnum):
    CLAIMED = "claimed"
    ALREADY_TAKEN = "already_taken"
    STALE = "stale"


class ReleaseOutcome(StrEnum):
    RELEASED = "released"
    NOT_RELEASED = "not_released"


@dataclass(frozen=True)
class ClaimResult:
    outcome: ClaimOutcome
    task_id: str
    volunteer_id: str

    @property
    def success(self) -> bool:
        return self.outcome is ClaimOutcome.CLAIMED

    @property
    def already_taken(self) -> bool:
        return self.outcome is ClaimOutcome.ALREADY_TAKEN


@dataclass(frozen=True)
class ReleaseResult:
    outcome: ReleaseOutcome
    task_id: str
    volunteer_id: str

    @property
    def success(self) -> bool:
        return self.outcome is ReleaseOutcome.RELEASED


def _iso_utc(value: datetime | str, *, field_name: str) -> str:
    """Normalize an aware timestamp to a canonical UTC ISO-8601 string."""
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value)
        except ValueError as exc:
            raise ValueError(f"{field_name} must be an ISO-8601 timestamp") from exc
    else:
        parsed = value
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field_name} must include a timezone offset")
    return parsed.astimezone(UTC).isoformat(timespec="seconds")


def _dynamodb_client(client: Any | None) -> Any:
    if client is not None:
        return client
    region = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION")
    if region:
        return boto3.client("dynamodb", region_name=region)
    return boto3.client("dynamodb")


def _error_code(exc: ClientError) -> str:
    return str(exc.response.get("Error", {}).get("Code", ""))


def _increment_counter(
    client: Any,
    stats_table: str,
    counter_name: str,
    amount: int = 1,
) -> None:
    """Atomically ADD to a Stats counter item (creates the item if absent)."""
    client.update_item(
        TableName=stats_table,
        Key={"counterName": {"S": counter_name}},
        UpdateExpression="ADD #value :amount",
        ExpressionAttributeNames={"#value": "value"},
        ExpressionAttributeValues={":amount": {"N": str(amount)}},
    )


def claim_task(
    task_id: str,
    volunteer_id: str,
    lease_expires_at: datetime | str,
    *,
    expected_nonce: str | None = None,
    callback_id: str | None = None,
    claim_nonce: str | None = None,
    updated_at: datetime | str | None = None,
    tasks_table: str | None = None,
    stats_table: str | None = None,
    client: Any | None = None,
) -> ClaimResult:
    """Atomically transition one Task offered -> claimed (DATA_MODEL expr. 4).

    In webhook mode, `expected_nonce` and `offeredTo` are checked atomically
    with the status. A failed condition for a stale round returns `STALE`;
    failure because the same round is no longer offered returns
    `ALREADY_TAKEN` and atomically increments doubleClaimsPrevented.
    """
    assert_legal_transition(CLAIM_FROM, CLAIM_TO)
    if not task_id or not volunteer_id:
        raise ValueError("task_id and volunteer_id must be non-empty")
    if any(
        value == ""
        for value in (expected_nonce, callback_id, claim_nonce)
        if value is not None
    ):
        raise ValueError("optional claim metadata must be non-empty when supplied")

    lease_value = _iso_utc(lease_expires_at, field_name="lease_expires_at")
    ddb = _dynamodb_client(client)
    resolved_tasks_table = tasks_table if tasks_table is not None else get_table_name("Tasks")
    resolved_stats_table = stats_table if stats_table is not None else get_table_name("Stats")
    update_expression = (
        "SET #status = :claimed, #claimedBy = :volunteer, "
        "#leaseExpiresAt = :lease, #version = #version + :one"
    )
    condition_expression = "#status = :offered"
    expression_names = {
        "#status": "status",
        "#claimedBy": "claimedBy",
        "#leaseExpiresAt": "leaseExpiresAt",
        "#version": "version",
    }
    expression_values = {
        ":claimed": {"S": CLAIM_TO},
        ":offered": {"S": CLAIM_FROM},
        ":volunteer": {"S": volunteer_id},
        ":lease": {"S": lease_value},
        ":one": {"N": "1"},
    }
    if expected_nonce is not None:
        condition_expression += (
            " AND #nonce = :expected_nonce AND contains(#offeredTo, :volunteer)"
        )
        expression_names.update({"#nonce": "nonce", "#offeredTo": "offeredTo"})
        expression_values[":expected_nonce"] = {"S": expected_nonce}
    if callback_id is not None:
        update_expression += ", #lastCallback = :callback_id"
        expression_names["#lastCallback"] = "lastCallback"
        expression_values[":callback_id"] = {"S": callback_id}
    if claim_nonce is not None:
        update_expression += ", #claimNonce = :claim_nonce"
        expression_names["#claimNonce"] = "claimNonce"
        expression_values[":claim_nonce"] = {"S": claim_nonce}
    if updated_at is not None:
        update_expression += ", #updatedAt = :updated_at"
        expression_names["#updatedAt"] = "updatedAt"
        expression_values[":updated_at"] = {
            "S": _iso_utc(updated_at, field_name="updated_at")
        }

    try:
        ddb.update_item(
            TableName=resolved_tasks_table,
            Key={"taskId": {"S": task_id}},
            UpdateExpression=update_expression,
            ConditionExpression=condition_expression,
            ExpressionAttributeNames=expression_names,
            ExpressionAttributeValues=expression_values,
        )
    except ClientError as exc:
        if _error_code(exc) != "ConditionalCheckFailedException":
            raise
        if expected_nonce is not None:
            response = ddb.get_item(
                TableName=resolved_tasks_table,
                Key={"taskId": {"S": task_id}},
                ConsistentRead=True,
            )
            current = response.get("Item", {})
            if current.get("nonce", {}).get("S") != expected_nonce:
                return ClaimResult(ClaimOutcome.STALE, task_id, volunteer_id)
            if current.get("status", {}).get("S") == CLAIM_FROM:
                return ClaimResult(ClaimOutcome.STALE, task_id, volunteer_id)
        _increment_counter(ddb, resolved_stats_table, "doubleClaimsPrevented")
        return ClaimResult(ClaimOutcome.ALREADY_TAKEN, task_id, volunteer_id)

    return ClaimResult(ClaimOutcome.CLAIMED, task_id, volunteer_id)


def release_claim(
    task_id: str,
    volunteer_id: str,
    now: datetime | str,
    *,
    tasks_table: str | None = None,
    stats_table: str | None = None,
    client: Any | None = None,
) -> ReleaseResult:
    """Conditionally release an expired claim, claimed -> reassigning (expr. 5).

    The single UpdateItem only succeeds while the task is claimed by this
    volunteer and `leaseExpiresAt < now`. On success, autoReassigned is
    incremented with an atomic ADD; a rejected release changes neither item
    nor counter.
    """
    assert_legal_transition(RELEASE_FROM, RELEASE_TO)
    if not task_id or not volunteer_id:
        raise ValueError("task_id and volunteer_id must be non-empty")

    now_value = _iso_utc(now, field_name="now")
    ddb = _dynamodb_client(client)
    resolved_tasks_table = tasks_table if tasks_table is not None else get_table_name("Tasks")
    resolved_stats_table = stats_table if stats_table is not None else get_table_name("Stats")

    try:
        ddb.update_item(
            TableName=resolved_tasks_table,
            Key={"taskId": {"S": task_id}},
            UpdateExpression=(
                "SET #status = :reassigning, #claimedBy = :null, "
                "#leaseExpiresAt = :null, #version = #version + :one"
            ),
            ConditionExpression=(
                "#taskId = :task_id AND #status = :claimed "
                "AND #claimedBy = :volunteer AND #leaseExpiresAt < :now"
            ),
            ExpressionAttributeNames={
                "#taskId": "taskId",
                "#status": "status",
                "#claimedBy": "claimedBy",
                "#leaseExpiresAt": "leaseExpiresAt",
                "#version": "version",
            },
            ExpressionAttributeValues={
                ":task_id": {"S": task_id},
                ":claimed": {"S": RELEASE_FROM},
                ":reassigning": {"S": RELEASE_TO},
                ":volunteer": {"S": volunteer_id},
                ":now": {"S": now_value},
                ":null": {"NULL": True},
                ":one": {"N": "1"},
            },
        )
    except ClientError as exc:
        if _error_code(exc) != "ConditionalCheckFailedException":
            raise
        return ReleaseResult(ReleaseOutcome.NOT_RELEASED, task_id, volunteer_id)

    _increment_counter(ddb, resolved_stats_table, "autoReassigned")
    return ReleaseResult(ReleaseOutcome.RELEASED, task_id, volunteer_id)
