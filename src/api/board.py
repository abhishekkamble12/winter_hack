"""Empty grouped board builder for T01's GET /board route."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

from common.config import get_table_name
from common.dynamo import get_item, rows_by_status
from common.models import Board, BoardItems, BoardTasks, Item, Stats, TaskBoardEntry

# Times in API responses use an explicit offset; the coordinator operates in IST.
IST = timezone(timedelta(hours=5, minutes=30), name="IST")


def build_empty_board(generated_at: datetime | None = None) -> Board:
    """Return the full grouped board shape with empty arrays for every status."""
    if generated_at is None:
        generated_at = datetime.now(IST)
    elif generated_at.tzinfo is None:
        generated_at = generated_at.replace(tzinfo=IST)
    else:
        generated_at = generated_at.astimezone(IST)

    return Board(
        items=BoardItems(),
        tasks=BoardTasks(),
        generatedAt=generated_at.replace(microsecond=0),
    )


def read_board(client):
    board = build_empty_board()
    for table, index, model, groups in (
        ("Items", "status-window-index", Item, board.items),
        ("Tasks", "status-lease-index", TaskBoardEntry, board.tasks),
    ):
        for status, entries in groups:
            rows = rows_by_status(client, get_table_name(table), index, status)
            entries.extend(model.model_validate(row) for row in rows)
    if os.environ.get("AWS_LAMBDA_FUNCTION_NAME"):
        # Chat IDs are transport identifiers. Keep them out of coordinator responses.
        for _, entries in board.tasks:
            for entry in entries:
                entry.offeredTo = []
                if entry.claimedBy:
                    entry.claimedBy = "Registered volunteer"
    return board


def read_stats(client):
    counters = {}
    for name in ("peopleCovered", "deliveries", "doubleClaimsPrevented", "autoReassigned"):
        row = get_item(client, get_table_name("Stats"), {"counterName": name})
        counters[name] = int(row["value"]) if row else 0
    return Stats(**counters, assumptions={"peopleCovered": "One delivered item per person."})
