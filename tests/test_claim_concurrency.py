"""20-way concurrent claim race against a moto-backed DynamoDB table."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any

import boto3
import pytest
from moto import mock_aws

from common.claim import ClaimResult, claim_task
from common.config import get_table_name
from scripts.claim_race import run_race

TASK_ID = "tk_synthetic_race"
WORKERS = 20
NOW = datetime(2026, 12, 17, 16, 0, tzinfo=UTC)


def _iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="seconds")


@pytest.fixture
def ddb(monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "ap-south-1")
    monkeypatch.setenv("TABLE_PREFIX", "test-claim-race")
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
        client.put_item(
            TableName=get_table_name("Tasks"),
            Item={
                "taskId": {"S": TASK_ID},
                "status": {"S": "offered"},
                "version": {"N": "1"},
            },
        )
        yield client


def test_claim_concurrency_single_winner(ddb: Any) -> None:
    lease_expires_at = NOW + timedelta(minutes=10)
    barrier = threading.Barrier(WORKERS)

    # Moto can lose increments inside a single UpdateItem under thread contention.
    # Serialize each mock database operation, leaving claim attempts concurrent.
    database = threading.Lock()

    class AtomicMotoClient:
        def update_item(self, **kwargs):
            with database:
                return ddb.update_item(**kwargs)

    def attempt(index: int) -> ClaimResult:
        worker_client = AtomicMotoClient()
        barrier.wait(timeout=10)
        return claim_task(
            TASK_ID,
            f"vol_synthetic_{index}",
            lease_expires_at,
            client=worker_client,
        )

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        results = list(pool.map(attempt, range(WORKERS)))

    winners = [result for result in results if result.success]
    already_taken = [result for result in results if result.outcome == "already_taken"]

    assert len(winners) == 1
    assert len(already_taken) == WORKERS - 1

    task = ddb.get_item(
        TableName=get_table_name("Tasks"),
        Key={"taskId": {"S": TASK_ID}},
    )["Item"]
    assert task["status"]["S"] == "claimed"
    assert task["claimedBy"]["S"] == winners[0].volunteer_id
    assert task["version"]["N"] == "2"

    stats = ddb.get_item(
        TableName=get_table_name("Stats"),
        Key={"counterName": {"S": "doubleClaimsPrevented"}},
    )
    assert int(stats["Item"]["value"]["N"]) == WORKERS - 1


def test_live_race_script_prints_only_sanitized_summary(ddb: Any, capsys) -> None:
    result = run_race(
        get_table_name("Tasks"),
        get_table_name("Stats"),
        region="ap-south-1",
        workers=1,
    )

    assert result == {"workers": 1, "winnerCount": 1, "loserCount": 0, "counterDelta": 0}
    assert capsys.readouterr().out == (
        '{"counterDelta": 0, "loserCount": 0, "winnerCount": 1, "workers": 1}\n'
    )
