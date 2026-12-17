"""Tests for Bedrock + Strands parser selection and fallback behavior."""

from __future__ import annotations

from typing import Any

from parser import service
from parser.schema import ParseResult, ParsedItem


def test_bedrock_selected_when_configured_and_falls_back_on_failure(monkeypatch: Any) -> None:
    monkeypatch.setenv("PARSER_MODE", "bedrock")

    def boom(*args: Any, **kwargs: Any) -> ParseResult:
        raise RuntimeError("ValidationException: Operation not allowed")

    monkeypatch.setattr(service, "_select_default_impl", lambda: boom)

    result = service.parse_text("30 blankets at Sector 4 Community Hall")
    assert result.parser == "rule-based-fallback"
    assert len(result.items) == 1
    assert result.items[0].quantity == 30


def test_bedrock_parser_result_preserves_identity_when_valid(monkeypatch: Any) -> None:
    def fake_bedrock(text: str, **kwargs: Any) -> ParseResult:
        return ParseResult(
            parser="bedrock-strands",
            items=[
                ParsedItem(
                    type="offer",
                    item_kind="blanket",
                    quantity=25,
                    location_text="Sector 4 Community Hall",
                    window_start=None,
                    window_end=None,
                    language="en",
                    confidence=0.92,
                )
            ],
        )

    result = service.parse_text("25 blankets at Sector 4 Community Hall", parser_impl=fake_bedrock)
    assert result.parser == "bedrock-strands"
    assert len(result.items) == 1
    assert result.items[0].quantity == 25
