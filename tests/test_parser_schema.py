"""Schema accept/reject checks for parser output (PARSER_SPEC section 2)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from parser.schema import ParsedItem, ParsedItems, ParseResult, make_review_stub


def _valid_payload() -> dict[str, object]:
    return {
        "type": "offer",
        "item_kind": "blanket",
        "quantity": 30,
        "location_text": "Sector 4 Community Hall",
        "window_start": None,
        "window_end": "2026-12-17T20:00:00+05:30",
        "language": "en",
        "confidence": 0.91,
    }


def test_parsed_item_accepts_valid_payload_and_optional_nulls() -> None:
    item = ParsedItem.model_validate(_valid_payload())
    assert item.quantity == 30
    assert item.window_end is not None
    assert item.window_end.isoformat() == "2026-12-17T20:00:00+05:30"
    minimal = ParsedItem.model_validate(
        {
            "type": "request",
            "item_kind": "jacket",
            "quantity": 5,
            "language": "hinglish",
            "confidence": 0.5,
        }
    )
    assert minimal.location_text is None
    assert minimal.window_start is None
    assert minimal.window_end is None


@pytest.mark.parametrize(
    "override",
    [
        {"extra_field": "not-allowed"},
        {"type": "action"},
        {"item_kind": "food"},
        {"language": "fr"},
        {"confidence": 1.01},
        {"confidence": -0.01},
        {"quantity": "thirty"},
        {"window_end": "2026-12-17T20:00:00"},
    ],
)
def test_parsed_item_rejects_invalid_shapes(override: dict[str, object]) -> None:
    payload = _valid_payload()
    payload.update(override)
    with pytest.raises(ValidationError):
        ParsedItem.model_validate(payload)


def test_quantity_bounds_are_left_to_guardrails_not_schema_rejection() -> None:
    payload = _valid_payload()
    payload["quantity"] = 0
    item = ParsedItem.model_validate(payload)
    assert item.quantity == 0


def test_parsed_items_and_parse_result_enforce_parser_identity() -> None:
    parsed_items = ParsedItems.model_validate({"items": [_valid_payload()]})
    result = ParseResult(items=parsed_items.items, parser="rule-based-fallback")
    assert result.parser == "rule-based-fallback"
    with pytest.raises(ValidationError):
        ParseResult(items=parsed_items.items, parser="magic-parser")


def test_review_stub_is_zero_confidence_and_schema_valid() -> None:
    stub = make_review_stub("bedrock-strands")
    assert stub.parser == "bedrock-strands"
    assert len(stub.items) == 1
    assert stub.items[0].confidence == 0.0
    assert stub.items[0].quantity == 0
