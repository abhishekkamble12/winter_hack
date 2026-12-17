"""Pydantic output schema for the parser (PARSER_SPEC section 2)."""

from __future__ import annotations

from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

ParserKind = Literal["bedrock-strands", "rule-based-fallback"]


class ParsedItem(BaseModel):
    """One structured offer/request extracted from untrusted message text."""

    model_config = ConfigDict(extra="forbid")

    type: Literal["offer", "request"] = Field(
        description="offer for items being given; request for items needed."
    )
    item_kind: Literal["blanket", "jacket", "other"] = Field(
        description="blanket, jacket, or other when the item is neither."
    )
    quantity: int = Field(description="Whole number of items; bounds checked by guardrails.")
    location_text: str | None = Field(default=None, description="Location as written, or null.")
    window_start: AwareDatetime | None = Field(
        default=None, description="Explicit timezone-aware ISO-8601 start, or null."
    )
    window_end: AwareDatetime | None = Field(
        default=None, description="Explicit timezone-aware ISO-8601 end, or null."
    )
    language: Literal["en", "hi", "mr", "hinglish"] = Field(description="Message language.")
    confidence: float = Field(ge=0.0, le=1.0, description="Parser self-reported confidence.")


class ParsedItems(BaseModel):
    """Structured-output wrapper used by the Strands parser."""

    model_config = ConfigDict(extra="forbid")

    items: list[ParsedItem]


class ParseResult(BaseModel):
    """Final parser output with deterministic parser identity."""

    model_config = ConfigDict(extra="forbid")

    items: list[ParsedItem]
    parser: ParserKind


def make_review_stub(parser: ParserKind) -> ParseResult:
    """Zero-confidence single-item result retaining raw text for review.

    ASSUMPTION: the schema requires enum values even for a validation-failure
    stub, so deterministic placeholders (offer/other/0) are used; confidence 0
    and quantity bounds force needsReview so nothing can bypass review.
    """
    return ParseResult(
        items=[
            ParsedItem(
                type="offer",
                item_kind="other",
                quantity=0,
                location_text=None,
                window_start=None,
                window_end=None,
                language="en",
                confidence=0.0,
            )
        ],
        parser=parser,
    )
