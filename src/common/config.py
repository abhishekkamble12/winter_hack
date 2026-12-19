"""Minimal configuration surface introduced by T01.

T02 extends this module with timeout profiles, secrets, and logging. T01 only
needs the canonical TABLE_PREFIX table-name resolution so table-name literals
do not spread through the codebase.
"""

from __future__ import annotations

import os
from typing import Literal

DEFAULT_TABLE_PREFIX = "blanket-run"
DEFAULT_PARSER_CONFIDENCE_THRESHOLD = 0.8
# ASSUMPTION: coordinator-set max defaults to 1000 until PARSER_MAX_QTY is set.
DEFAULT_PARSER_MAX_QTY = 1000

TableEntity = Literal["Items", "Tasks", "Volunteers", "Locations", "Stats", "ProcessedUpdates"]
TABLE_ENTITIES: tuple[TableEntity, ...] = (
    "Items",
    "Tasks",
    "Volunteers",
    "Locations",
    "Stats",
    "ProcessedUpdates",
)


def get_table_prefix() -> str:
    """Return TABLE_PREFIX, falling back to the module default."""
    return os.environ.get("TABLE_PREFIX") or DEFAULT_TABLE_PREFIX


def get_table_name(entity: TableEntity) -> str:
    """Resolve one table name using TABLE_PREFIX."""
    return f"{get_table_prefix()}-{entity}"


def get_table_names() -> dict[TableEntity, str]:
    """Resolve all six DynamoDB table names using TABLE_PREFIX."""
    prefix = get_table_prefix()
    return {entity: f"{prefix}-{entity}" for entity in TABLE_ENTITIES}


def get_parser_confidence_threshold() -> float:
    """Return PARSER_CONFIDENCE_THRESHOLD (0..1), default 0.8."""
    raw = os.environ.get("PARSER_CONFIDENCE_THRESHOLD", "").strip()
    if not raw:
        return DEFAULT_PARSER_CONFIDENCE_THRESHOLD
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError("PARSER_CONFIDENCE_THRESHOLD must be a number between 0 and 1") from exc
    if not 0.0 <= value <= 1.0:
        raise ValueError("PARSER_CONFIDENCE_THRESHOLD must be between 0 and 1")
    return value


def get_parser_max_qty() -> int:
    """Return PARSER_MAX_QTY, default 1000."""
    raw = os.environ.get("PARSER_MAX_QTY", "").strip()
    if not raw:
        return DEFAULT_PARSER_MAX_QTY
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError("PARSER_MAX_QTY must be a positive integer") from exc
    if value < 1:
        raise ValueError("PARSER_MAX_QTY must be a positive integer")
    return value


def get_parser_model_id() -> str | None:
    """Return PARSER_MODEL_ID from config, or None when Bedrock is not configured.

    Model IDs never have literals/defaults in code (VERIFY-1/2/3).
    """
    raw = os.environ.get("PARSER_MODEL_ID", "").strip()
    return raw or None


# Local demo uses the short profile from docs/WORKFLOW.md by default.
def local_timeouts():
    demo = os.getenv("DEMO_SPEED", "1") == "1"
    return {
        "offered": 10 if demo else 600,
        "claimed": 8 if demo else 2700,
        "picked_up": 12 if demo else 10800,
    }


LOCAL_ROUNDS = (("Asha", "Kabir", "Meera"), ("Ravi", "Nisha", "Dev"), ("Isha", "Aman", "Sana"))
