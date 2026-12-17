"""Deterministic rule-based fallback parser (PARSER_SPEC section 6).

This parser never calls a model. It handles the demo message format with
quantity/item/type regexes and the approved location list, emits conservative
confidence (0.5, always below the default review threshold), and identifies
itself honestly as ``rule-based-fallback``.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone

from common.config import get_parser_confidence_threshold, get_parser_max_qty
from parser.locations import (
    ApprovedLocation,
    extract_location_text,
    extract_unresolved_location_text,
    get_approved_locations,
)
from parser.schema import ParsedItem, ParseResult

IST = timezone(timedelta(hours=5, minutes=30), name="IST")
FALLBACK_CONFIDENCE = 0.5

_BLANKET_WORDS = (
    "blankets",
    "blanket",
    "kambal",
    "कंबल",
    "कम्बल",
    "चादर",
    "चादरी",
    "ब्लँकेट",
)
_JACKET_WORDS = ("jackets", "jacket", "जैकेट", "जॅकेट")

_REQUEST_CUES = (
    "required",
    "require",
    "needs",
    "need",
    "chahiye",
    "chaiye",
    "चाहिए",
    "आवश्यक",
    "जरूरत",
    "हवे",
    "हवी",
    "गरज",
    "bhejo",
    "भेजो",
    "पाठवा",
    "thand",
    "ठंड",
    "थंडी",
    "jaldi",
    "जल्दी",
    "help",
    "मदद",
    "मदत",
)
_OFFER_CUES = (
    "available",
    "free",
    "giving",
    "give",
    "donate",
    "donation",
    "ready",
    "extra",
    "spare",
    "pick",
    "collect",
    "offering",
    "offer",
    "उपलब्ध",
    "दान",
    "तयार",
    "देऊ",
    "दे सकते",
    "de sakte",
    "de sakta",
    "mil jayega",
)

_HINGLISH_TOKENS = (
    "kambal",
    "chahiye",
    "chaiye",
    "hai",
    "hain",
    "tak",
    "ke",
    "ka",
    "ki",
    "ko",
    "paas",
    "niche",
    "bhejo",
    "jaldi",
    "thand",
    "karo",
    "kar",
    "lo",
    "sakte",
    "sakta",
    "milega",
    "wala",
    "wali",
    "mein",
)
_MARATHI_MARKERS = (
    "आहे",
    "आहेत",
    "आणि",
    "हवे",
    "हवी",
    "जवळ",
    "मदत",
    "द्या",
    "नका",
    "थंडी",
    "पाठवा",
    "करा",
)
_HINDI_MARKERS = (
    "है",
    "हैं",
    "चाहिए",
    "और",
    "करो",
    "पास",
    "लोग",
    "भेजो",
    "जरूरत",
    "ठंड",
    "जल्दी",
    "कंबल",
)

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_TIME_RE = re.compile(
    r"\b(?:till|until|by|tak|to|se)?\s*(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b"
    r"(?:\s*(?:tak|baje))?",
    flags=re.IGNORECASE,
)
_QUANTITY_RE = re.compile(r"(?<![\d.])(\d{1,6})(?![\d.])")


def _cue_pattern(cues: Sequence[str]) -> re.Pattern[str]:
    ordered = sorted(cues, key=len, reverse=True)
    body = "|".join(re.escape(cue) for cue in ordered)
    return re.compile(rf"(?<!\w)(?:{body})(?!\w)", flags=re.IGNORECASE)


_REQUEST_RE = _cue_pattern(_REQUEST_CUES)
_OFFER_RE = _cue_pattern(_OFFER_CUES)
_BLANKET_RE = _cue_pattern(_BLANKET_WORDS)
_JACKET_RE = _cue_pattern(_JACKET_WORDS)
_HINGLISH_RE = _cue_pattern(_HINGLISH_TOKENS)


def _detect_item_kind(text: str) -> str:
    blanket_match = _BLANKET_RE.search(text)
    jacket_match = _JACKET_RE.search(text)
    if blanket_match and jacket_match:
        return "blanket" if blanket_match.start() <= jacket_match.start() else "jacket"
    if blanket_match:
        return "blanket"
    if jacket_match:
        return "jacket"
    return "other"


def _detect_type(text: str) -> str:
    request_match = _REQUEST_RE.search(text)
    offer_match = _OFFER_RE.search(text)
    if request_match and offer_match:
        return "request" if request_match.start() <= offer_match.start() else "offer"
    if request_match:
        return "request"
    return "offer"


def _detect_language(text: str) -> str:
    if _DEVANAGARI_RE.search(text):
        if any(marker in text for marker in _MARATHI_MARKERS):
            return "mr"
        if any(marker in text for marker in _HINDI_MARKERS):
            return "hi"
        return "hi"
    if _HINGLISH_RE.search(text):
        return "hinglish"
    return "en"


def _parse_now(now: datetime | str | None) -> datetime:
    if now is None:
        return datetime.now(IST)
    parsed = datetime.fromisoformat(now) if isinstance(now, str) else now
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return parsed.replace(tzinfo=IST)
    return parsed.astimezone(IST)


def _resolve_window_end(text: str, now: datetime) -> datetime | None:
    match = _TIME_RE.search(text)
    if match is None:
        return None
    hour = int(match.group(1))
    minute = int(match.group(2) or "0")
    meridiem = match.group(3).lower()
    if hour < 1 or hour > 12 or minute > 59:
        return None
    if meridiem == "pm" and hour != 12:
        hour += 12
    elif meridiem == "am" and hour == 12:
        hour = 0
    candidate = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if candidate < now:
        candidate += timedelta(days=1)
    return candidate


def _parse_segment(
    segment: str,
    *,
    now: datetime,
    locations: Sequence[ApprovedLocation],
) -> ParsedItem | None:
    item_kind = _detect_item_kind(segment)
    request_match = _REQUEST_RE.search(segment)
    offer_match = _OFFER_RE.search(segment)
    location_text = extract_location_text(segment, locations)
    has_anchor = (
        item_kind != "other"
        or request_match is not None
        or offer_match is not None
        or location_text is not None
    )
    if not has_anchor:
        return None

    window_end = _resolve_window_end(segment, now)

    cleaned = segment
    if location_text is not None:
        cleaned = re.sub(re.escape(location_text), " ", cleaned, flags=re.IGNORECASE)
    cleaned = _TIME_RE.sub(" ", cleaned)
    quantity_match = _QUANTITY_RE.search(cleaned)
    quantity = int(quantity_match.group(1)) if quantity_match else 0

    if location_text is None:
        location_text = extract_unresolved_location_text(segment)

    return ParsedItem(
        type=_detect_type(segment),  # type: ignore[arg-type]
        item_kind=item_kind,  # type: ignore[arg-type]
        quantity=quantity,
        location_text=location_text,
        window_start=None,
        window_end=window_end,
        language=_detect_language(segment),  # type: ignore[arg-type]
        confidence=FALLBACK_CONFIDENCE,
    )


def parse_with_fallback(
    text: str,
    *,
    now: datetime | str | None = None,
    locations: Sequence[ApprovedLocation] | None = None,
) -> ParseResult:
    """Parse one untrusted message with deterministic rules only."""
    # Keep config accessors exercised so malformed env config fails fast.
    get_parser_confidence_threshold()
    get_parser_max_qty()

    approved = locations if locations is not None else get_approved_locations()
    now_ist = _parse_now(now)

    segments = [part.strip() for part in re.split(r"[\r\n]+|;\s*", text) if part.strip()]
    items: list[ParsedItem] = []
    for segment in segments:
        parsed = _parse_segment(segment, now=now_ist, locations=approved)
        if parsed is not None:
            items.append(parsed)

    return ParseResult(items=items, parser="rule-based-fallback")
