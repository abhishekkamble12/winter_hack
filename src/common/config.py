"""Minimal configuration surface introduced by T01.

T02 extends this module with timeout profiles, secrets, and logging. T01 only
needs the canonical TABLE_PREFIX table-name resolution so table-name literals
do not spread through the codebase.
"""

from __future__ import annotations

import os
from typing import Literal

DEFAULT_TABLE_PREFIX = "blanket-run"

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
