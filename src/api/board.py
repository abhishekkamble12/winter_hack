"""Empty grouped board builder for T01's GET /board route."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from common.models import Board, BoardItems, BoardTasks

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
