"""Approved location loading and deterministic alias matching.

Locations come from the coordinator-approved synthetic dataset in data/.
Matching never guesses an unapproved locationId.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Sequence
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

DATA_DIR = Path("/opt") if Path("/opt/gazetteer.json").is_file() else Path(__file__).resolve().parents[2] / "data"
SHELTERS_PATH = DATA_DIR / "shelters.json"
GAZETTEER_PATH = DATA_DIR / "gazetteer.json"

FUZZY_MATCH_THRESHOLD = 0.82


class ApprovedLocation(BaseModel):
    """One approved synthetic location from data/shelters.json + gazetteer."""

    model_config = ConfigDict(extra="forbid")

    locationId: str
    name: str
    kind: Literal["shelter", "area"]
    aliases: list[str]
    lat: float | None = None
    lon: float | None = None


def _normalize(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text).casefold()
    normalized = re.sub(r"[^\w\u0900-\u097F]+", " ", normalized)
    return re.sub(r"\s+", " ", normalized).strip()


def load_approved_locations(
    shelters_path: Path = SHELTERS_PATH,
    gazetteer_path: Path = GAZETTEER_PATH,
) -> list[ApprovedLocation]:
    """Load approved locations and merge optional gazetteer coordinates."""
    with shelters_path.open(encoding="utf-8") as shelters_file:
        shelters_payload = json.load(shelters_file)
    with gazetteer_path.open(encoding="utf-8") as gazetteer_file:
        gazetteer_payload = json.load(gazetteer_file)

    coordinates = gazetteer_payload.get("locations", {})
    locations: list[ApprovedLocation] = []
    for raw in shelters_payload["locations"]:
        coords = coordinates.get(raw["locationId"], {})
        locations.append(
            ApprovedLocation(
                locationId=raw["locationId"],
                name=raw["name"],
                kind=raw["kind"],
                aliases=list(raw["aliases"]),
                lat=coords.get("lat"),
                lon=coords.get("lon"),
            )
        )
    return locations


@lru_cache(maxsize=1)
def get_approved_locations() -> tuple[ApprovedLocation, ...]:
    """Return the cached approved synthetic location list."""
    return tuple(load_approved_locations())


def _candidates(location: ApprovedLocation) -> list[str]:
    return [location.name, *location.aliases]


def _match_score(query_norm: str, candidate_norm: str) -> float:
    if not query_norm or not candidate_norm:
        return 0.0
    if query_norm == candidate_norm:
        return 1.0
    if candidate_norm in query_norm or query_norm in candidate_norm:
        return 0.95
    return SequenceMatcher(None, query_norm, candidate_norm).ratio()


def resolve_location(
    location_text: str | None,
    locations: Sequence[ApprovedLocation] | None = None,
) -> str | None:
    """Resolve raw location text to one approved locationId, or None.

    Deterministic scoring: exact match, substring containment, then fuzzy ratio.
    Ties break on locationId so results are stable across runs.
    """
    if location_text is None:
        return None
    query_norm = _normalize(location_text)
    if not query_norm:
        return None
    approved = locations if locations is not None else get_approved_locations()

    best: tuple[float, str] | None = None
    for location in approved:
        for candidate in _candidates(location):
            score = _match_score(query_norm, _normalize(candidate))
            if score < FUZZY_MATCH_THRESHOLD:
                continue
            key = (score, location.locationId)
            if best is None or key > best:
                best = key
    return best[1] if best is not None else None


def extract_location_text(
    text: str,
    locations: Sequence[ApprovedLocation] | None = None,
) -> str | None:
    """Return the longest approved name/alias mentioned in text, if any."""
    approved = locations if locations is not None else get_approved_locations()
    normalized_text = _normalize(text)
    best: tuple[int, str, str] | None = None

    for location in approved:
        for candidate in _candidates(location):
            candidate_norm = _normalize(candidate)
            if not candidate_norm:
                continue
            # Case-insensitive literal match preserves the message's own wording.
            pattern = r"(?<!\w)" + r"\s+".join(
                re.escape(part) for part in candidate.strip().split()
            ) + r"(?!\w)"
            literal = re.search(pattern, text, flags=re.IGNORECASE)
            if literal is not None:
                matched_text = literal.group(0)
            elif candidate_norm in normalized_text:
                matched_text = candidate
            else:
                continue
            score = (len(candidate_norm), location.locationId, matched_text)
            if best is None or score[0] > best[0] or (
                score[0] == best[0] and (score[1], score[2]) > (best[1], best[2])
            ):
                best = score

    return best[2] if best is not None else None


_UNKNOWN_LOCATION_PATTERNS = (
    re.compile(
        r"\b(?:at|near|outside|in)\s+([^,.;\n]+?)(?=\s+(?:free|till|until|by|from|for|"
        r"tonight|today|available|ready|pick)\b|[,.;]|$)",
        flags=re.IGNORECASE,
    ),
    re.compile(
        r"([A-Za-z\u0900-\u097F][\w\u0900-\u097F]*(?:\s+[\w\u0900-\u097F]+){0,4})\s+"
        r"(?:ke paas|ke niche|ke andar|niche|paas)\b",
        flags=re.IGNORECASE,
    ),
)


def extract_unresolved_location_text(text: str) -> str | None:
    """Extract a raw location phrase when it does not match the approved list."""
    for pattern in _UNKNOWN_LOCATION_PATTERNS:
        match = pattern.search(text)
        if match is not None:
            candidate = match.group(1).strip(" ,.;")
            if candidate:
                return candidate
    return None
