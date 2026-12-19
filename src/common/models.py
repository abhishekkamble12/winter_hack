"""Pydantic envelopes for API responses.

T01 defines the board and stats shapes from docs/openapi.yaml. Response models
use explicit allow-listed fields; TaskBoardEntry deliberately has no tokens
field, so Step Functions tokens can never be serialized into API payloads.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class ItemType(StrEnum):
    offer = "offer"
    request = "request"


class ItemKind(StrEnum):
    blanket = "blanket"
    jacket = "jacket"
    other = "other"


class Language(StrEnum):
    en = "en"
    hi = "hi"
    mr = "mr"
    hinglish = "hinglish"


class ItemStatus(StrEnum):
    pending_review = "pending_review"
    open = "open"
    partially_assigned = "partially_assigned"
    fulfilled = "fulfilled"
    expired = "expired"
    rejected = "rejected"


class TaskStatus(StrEnum):
    proposed = "proposed"
    offered = "offered"
    claimed = "claimed"
    picked_up = "picked_up"
    delivered = "delivered"
    reassigning = "reassigning"
    escalated = "escalated"
    cancelled = "cancelled"


ITEM_STATUSES: tuple[str, ...] = tuple(status.value for status in ItemStatus)
TASK_STATUSES: tuple[str, ...] = tuple(status.value for status in TaskStatus)


class Item(BaseModel):
    model_config = ConfigDict(extra="ignore")

    itemId: str
    type: ItemType
    itemKind: ItemKind
    qtyTotal: int = Field(ge=0)
    qtyRemaining: int = Field(ge=0)
    locationId: str | None = None
    rawLocation: str | None = None
    windowStart: str | None = None
    windowEnd: str | None = None
    status: ItemStatus
    confidence: float = Field(ge=0.0, le=1.0)
    language: Language
    rawText: str
    needsReview: bool = False
    version: int = Field(ge=0)


class TaskBoardEntry(BaseModel):
    model_config = ConfigDict(extra="ignore")

    taskId: str
    offerId: str
    requestId: str
    qty: int = Field(ge=0)
    claimedBy: str | None = None
    offeredTo: list[str] = Field(default_factory=list)
    leaseExpiresAt: str | None = None
    timeoutReason: str | None = None
    attempt: int = Field(ge=0)
    status: TaskStatus
    version: int = Field(ge=0)


class BoardItems(BaseModel):
    pending_review: list[Item] = Field(default_factory=list)
    open: list[Item] = Field(default_factory=list)
    partially_assigned: list[Item] = Field(default_factory=list)
    fulfilled: list[Item] = Field(default_factory=list)
    expired: list[Item] = Field(default_factory=list)
    rejected: list[Item] = Field(default_factory=list)


class BoardTasks(BaseModel):
    proposed: list[TaskBoardEntry] = Field(default_factory=list)
    offered: list[TaskBoardEntry] = Field(default_factory=list)
    claimed: list[TaskBoardEntry] = Field(default_factory=list)
    picked_up: list[TaskBoardEntry] = Field(default_factory=list)
    delivered: list[TaskBoardEntry] = Field(default_factory=list)
    reassigning: list[TaskBoardEntry] = Field(default_factory=list)
    escalated: list[TaskBoardEntry] = Field(default_factory=list)
    cancelled: list[TaskBoardEntry] = Field(default_factory=list)


class Board(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: BoardItems
    tasks: BoardTasks
    generatedAt: datetime


class Stats(BaseModel):
    model_config = ConfigDict(extra="forbid")

    peopleCovered: int = Field(default=0, ge=0)
    doubleClaimsPrevented: int = Field(default=0, ge=0)
    autoReassigned: int = Field(default=0, ge=0)
    deliveries: int = Field(default=0, ge=0)
    assumptions: dict[str, str] = Field(default_factory=dict)


class ErrorResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    error: str
    correlationId: str | None = None


class IngestResult(BaseModel):
    items: list[Item]
    parser: str
