"""POST /ingest: parse untrusted text and persist pending_review Items."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from common.config import get_table_name
from common.dynamo import get_dynamodb_client, put_item
from common.models import IngestResult, Item
from parser.guardrails import guard_parse_result
from parser.locations import ApprovedLocation
from parser.service import parse_text

IST = timezone(timedelta(hours=5, minutes=30), name="IST")


def _now_iso(now: datetime | str | None) -> str:
    if now is None:
        value = datetime.now(IST)
    elif isinstance(now, str):
        value = datetime.fromisoformat(now)
    else:
        value = now
    if value.tzinfo is None or value.utcoffset() is None:
        value = value.replace(tzinfo=IST)
    return value.astimezone(IST).isoformat(timespec="seconds")


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.astimezone(value.tzinfo).isoformat(timespec="seconds")


def ingest_text(
    raw_text: str,
    *,
    client: Any | None = None,
    now: datetime | str | None = None,
    locations: Sequence[ApprovedLocation] | None = None,
    parser_impl: Callable[..., Any] | None = None,
) -> IngestResult:
    """Parse raw_text, validate/guard every item, persist pending_review rows."""
    parsed = parse_text(
        raw_text,
        now=now,
        locations=locations,
        parser_impl=parser_impl,
    )
    guarded = guard_parse_result(parsed, locations=locations)
    created_at = _now_iso(now)
    ddb = get_dynamodb_client(client)
    table_name = get_table_name("Items")

    items: list[Item] = []
    for entry in guarded:
        parsed_item = entry.item
        quantity = max(parsed_item.quantity, 0)
        item_id = f"it_{uuid.uuid4().hex}"
        item = Item(
            itemId=item_id,
            type=parsed_item.type,
            itemKind=parsed_item.item_kind,
            qtyTotal=quantity,
            qtyRemaining=quantity,
            locationId=entry.locationId,
            rawLocation=parsed_item.location_text,
            windowStart=_iso(parsed_item.window_start),
            windowEnd=_iso(parsed_item.window_end),
            status="pending_review",
            confidence=parsed_item.confidence,
            language=parsed_item.language,
            rawText=raw_text,
            needsReview=entry.needsReview,
            version=1,
        )
        record: dict[str, Any] = item.model_dump()
        record["confidence"] = Decimal(str(item.confidence))
        record["createdAt"] = created_at
        put_item(ddb, table_name, record)
        items.append(item)

    return IngestResult(items=items, parser=parsed.parser)
