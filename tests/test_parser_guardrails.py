"""Guardrail tests: bounds, confidence threshold, and location resolution."""

from __future__ import annotations

import pytest

from parser.guardrails import guard_parse_result
from parser.locations import get_approved_locations
from parser.schema import ParsedItem, ParseResult


def _item(**overrides: object) -> ParsedItem:
    payload: dict[str, object] = {
        "type": "offer",
        "item_kind": "blanket",
        "quantity": 10,
        "location_text": "Sector 4 Community Hall",
        "window_start": None,
        "window_end": None,
        "language": "en",
        "confidence": 0.9,
    }
    payload.update(overrides)
    return ParsedItem.model_validate(payload)


def _guard(*items: ParsedItem, **kwargs: object):
    result = ParseResult(items=list(items), parser="bedrock-strands")
    return guard_parse_result(result, locations=get_approved_locations(), **kwargs)


def test_high_confidence_resolved_item_does_not_need_review() -> None:
    guarded = _guard(_item())
    assert guarded[0].locationId == "loc_sector4_hall"
    assert guarded[0].needsReview is False


def test_low_confidence_forces_review_even_with_resolved_location() -> None:
    guarded = _guard(_item(confidence=0.79))
    assert guarded[0].locationId == "loc_sector4_hall"
    assert guarded[0].needsReview is True


def test_unknown_location_forces_review_and_never_guesses_location_id() -> None:
    guarded = _guard(_item(location_text="Mystery Corner", confidence=0.99))
    assert guarded[0].locationId is None
    assert guarded[0].needsReview is True


@pytest.mark.parametrize("quantity", [0, -1, 1001])
def test_quantity_out_of_bounds_forces_review(quantity: int) -> None:
    guarded = _guard(_item(quantity=quantity))
    assert guarded[0].needsReview is True


@pytest.mark.parametrize("quantity", [1, 1000])
def test_quantity_bounds_are_inclusive(quantity: int) -> None:
    guarded = _guard(_item(quantity=quantity))
    assert guarded[0].needsReview is False


def test_threshold_and_max_qty_come_from_config(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PARSER_CONFIDENCE_THRESHOLD", "0.95")
    monkeypatch.setenv("PARSER_MAX_QTY", "20")
    result = ParseResult(
        items=[_item(confidence=0.9), _item(confidence=0.96, quantity=21)],
        parser="bedrock-strands",
    )
    guarded = guard_parse_result(result, locations=get_approved_locations())
    assert [entry.needsReview for entry in guarded] == [True, True]
