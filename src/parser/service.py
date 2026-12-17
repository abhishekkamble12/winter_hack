"""Parser service entry point with pydantic boundary validation.

Step 2 exposes the deterministic fallback behind this interface; the Bedrock
+ Strands implementation arrives in step 3 and uses the same return shape.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ValidationError

from parser.bedrock_strands import parse_with_bedrock
from parser.fallback import parse_with_fallback
from parser.locations import ApprovedLocation
from parser.schema import ParseResult, make_review_stub

FALLBACK_PARSER = "rule-based-fallback"
BEDROCK_PARSER = "bedrock-strands"

ParserImpl = Callable[..., Any]


def _parser_identity(raw: Any, default: str = FALLBACK_PARSER) -> str:
    identity = getattr(raw, "parser", None)
    if identity is None and isinstance(raw, BaseModel):
        identity = getattr(raw, "parser", None)
    if isinstance(raw, dict):
        identity = raw.get("parser", identity)
    if identity in (FALLBACK_PARSER, BEDROCK_PARSER):
        return str(identity)
    return default


def validate_parse_result(raw: Any, *, default_parser: str = FALLBACK_PARSER) -> ParseResult:
    """Validate parser output with pydantic; invalid output becomes a review stub."""
    try:
        if isinstance(raw, BaseModel):
            payload = raw.model_dump()
        else:
            payload = raw
        return ParseResult.model_validate(payload)
    except (ValidationError, ValueError, TypeError, AttributeError):
        return make_review_stub(_parser_identity(raw, default_parser))  # type: ignore[arg-type]


def _select_default_impl() -> ParserImpl:
    mode = os.environ.get("PARSER_MODE", "").strip().lower()
    if mode == "bedrock":
        return parse_with_bedrock
    if mode == "fallback":
        return parse_with_fallback
    if os.environ.get("PARSER_MODEL_ID", "").strip():
        return parse_with_bedrock
    return parse_with_fallback


def parse_text(
    text: str,
    *,
    now: datetime | str | None = None,
    locations: Sequence[ApprovedLocation] | None = None,
    parser_impl: ParserImpl | None = None,
) -> ParseResult:
    """Parse untrusted message text and return a schema-validated ParseResult."""
    implementation = parser_impl if parser_impl is not None else _select_default_impl()
    try:
        raw = implementation(text, now=now, locations=locations)
    except Exception:  # noqa: BLE001 - parser boundary must never crash ingest
        if implementation is not parse_with_fallback:
            try:
                raw = parse_with_fallback(text, now=now, locations=locations)
            except Exception:  # noqa: BLE001
                raw = None
        else:
            raw = None
    return validate_parse_result(raw)
