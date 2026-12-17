"""Deterministic parser guardrails (PARSER_SPEC section 4)."""

from __future__ import annotations

from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict

from common.config import get_parser_confidence_threshold, get_parser_max_qty
from parser.locations import ApprovedLocation, get_approved_locations, resolve_location
from parser.schema import ParsedItem, ParseResult


class GuardedItem(BaseModel):
    """A parsed item after deterministic guardrail evaluation."""

    model_config = ConfigDict(extra="forbid")

    item: ParsedItem
    locationId: str | None = None
    needsReview: bool = True


def guard_parse_result(
    result: ParseResult,
    *,
    locations: Sequence[ApprovedLocation] | None = None,
    threshold: float | None = None,
    max_qty: int | None = None,
) -> list[GuardedItem]:
    """Resolve locations and force review on low confidence, bad bounds, or unknown place."""
    approved = locations if locations is not None else get_approved_locations()
    confidence_threshold = (
        threshold if threshold is not None else get_parser_confidence_threshold()
    )
    quantity_max = max_qty if max_qty is not None else get_parser_max_qty()

    guarded: list[GuardedItem] = []
    for item in result.items:
        location_id = resolve_location(item.location_text, approved)
        quantity_in_bounds = 1 <= item.quantity <= quantity_max
        needs_review = (
            item.confidence < confidence_threshold
            or location_id is None
            or not quantity_in_bounds
        )
        guarded.append(
            GuardedItem(
                item=item,
                locationId=location_id,
                needsReview=needs_review,
            )
        )
    return guarded
