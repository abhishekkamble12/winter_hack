"""Live 20-way claim race against a deployed dev Tasks/Stats table.

Environment:
  TABLE_NAME        deployed Tasks table name (e.g. blanket-run-Tasks)
  STATS_TABLE_NAME  optional; defaults to replacing a trailing "-Tasks" with "-Stats"
  AWS_REGION        region for boto3 (or AWS_DEFAULT_REGION / local AWS profile)

Synthetic task rows only; never run against production data.
"""

from __future__ import annotations

import os
import sys
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import boto3

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from common.claim import ClaimResult, claim_task

WORKERS = 20
COUNTER_NAME = "doubleClaimsPrevented"
TASK_VERSION_BEFORE = "1"
TASK_VERSION_AFTER = "2"


def _iso_utc(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="seconds")


def _new_client(region: str | None) -> Any:
    if region:
        return boto3.client("dynamodb", region_name=region)
    return boto3.client("dynamodb")


def _resolve_tables() -> tuple[str, str, str | None]:
    region = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION")
    tasks_table = os.environ.get("TABLE_NAME") or os.environ.get("TASKS_TABLE")
    stats_table = os.environ.get("STATS_TABLE_NAME") or os.environ.get("STATS_TABLE")
    prefix = os.environ.get("TABLE_PREFIX")
    if not tasks_table and prefix:
        tasks_table = f"{prefix}-Tasks"
        stats_table = stats_table or f"{prefix}-Stats"
    if not tasks_table:
        raise SystemExit(
            "Set TABLE_NAME to the deployed Tasks table name (e.g. blanket-run-Tasks)."
        )
    if not stats_table:
        if tasks_table.endswith("-Tasks"):
            stats_table = f"{tasks_table[: -len('Tasks')]}Stats"
        else:
            raise SystemExit(
                "Set STATS_TABLE_NAME (cannot derive Stats table from TABLE_NAME)."
            )
    return tasks_table, stats_table, region


def _read_counter(client: Any, stats_table: str) -> int:
    response = client.get_item(
        TableName=stats_table,
        Key={"counterName": {"S": COUNTER_NAME}},
    )
    return int(response.get("Item", {}).get("value", {}).get("N", "0"))


def _seed_offered_task(client: Any, tasks_table: str, task_id: str, now: datetime) -> None:
    now_iso = _iso_utc(now)
    client.put_item(
        TableName=tasks_table,
        Item={
            "taskId": {"S": task_id},
            "offerId": {"S": "it_synthetic_offer"},
            "requestId": {"S": "it_synthetic_request"},
            "itemKind": {"S": "blanket"},
            "qty": {"N": "1"},
            "status": {"S": "offered"},
            "attempt": {"N": "1"},
            "offeredTo": {"L": []},
            "tokens": {"M": {}},
            "createdAt": {"S": now_iso},
            "updatedAt": {"S": now_iso},
            "version": {"N": TASK_VERSION_BEFORE},
        },
    )


def run_race(
    tasks_table: str,
    stats_table: str,
    *,
    region: str | None = None,
    workers: int = WORKERS,
) -> dict[str, Any]:
    client = _new_client(region)
    now = datetime.now(UTC)
    task_id = f"tk_synthetic_race_{uuid.uuid4().hex[:10]}"
    lease_expires_at = now + timedelta(minutes=5)

    _seed_offered_task(client, tasks_table, task_id, now)
    counter_before = _read_counter(client, stats_table)

    barrier = threading.Barrier(workers)

    def attempt(index: int) -> ClaimResult:
        worker_client = _new_client(region)
        barrier.wait(timeout=30)
        return claim_task(
            task_id,
            f"vol_synthetic_{index:02d}",
            lease_expires_at,
            tasks_table=tasks_table,
            stats_table=stats_table,
            client=worker_client,
        )

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(attempt, range(workers)))

    winners = [result for result in results if result.success]
    already_taken = [result for result in results if result.outcome == "already_taken"]
    counter_after = _read_counter(client, stats_table)
    counter_delta = counter_after - counter_before
    task_response = client.get_item(
        TableName=tasks_table,
        Key={"taskId": {"S": task_id}},
        ConsistentRead=True,
    )
    task = task_response.get("Item", {})

    summary = {
        "taskId": task_id,
        "tasksTable": tasks_table,
        "statsTable": stats_table,
        "workers": workers,
        "winners": len(winners),
        "alreadyTaken": len(already_taken),
        "counterBefore": counter_before,
        "counterAfter": counter_after,
        "counterDelta": counter_delta,
        "taskStatus": task.get("status", {}).get("S"),
        "claimedBy": task.get("claimedBy", {}).get("S"),
        "taskVersion": task.get("version", {}).get("N"),
        "winner": winners[0].volunteer_id if len(winners) == 1 else None,
    }

    for key, value in summary.items():
        print(f"{key}: {value}")

    failures: list[str] = []
    if len(winners) != 1:
        failures.append(f"expected exactly 1 winner, got {len(winners)}")
    if len(already_taken) != workers - 1:
        failures.append(f"expected {workers - 1} already_taken, got {len(already_taken)}")
    if counter_delta != workers - 1:
        failures.append(
            f"expected {COUNTER_NAME} delta {workers - 1}, got {counter_delta}"
        )
    if summary["taskStatus"] != "claimed":
        failures.append(f"expected task status claimed, got {summary['taskStatus']}")
    if len(winners) == 1 and summary["claimedBy"] != winners[0].volunteer_id:
        failures.append("task claimedBy does not match the winner")
    if summary["taskVersion"] != TASK_VERSION_AFTER:
        failures.append(
            f"expected task version {TASK_VERSION_AFTER}, got {summary['taskVersion']}"
        )
    if failures:
        raise SystemExit("CLAIM RACE FAILED: " + "; ".join(failures))
    return summary


def main() -> int:
    tasks_table, stats_table, region = _resolve_tables()
    run_race(tasks_table, stats_table, region=region)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
