"""Offline tests for the T01 empty board payload and route handler."""

from __future__ import annotations

import json
from datetime import datetime

import pytest

from api.board import IST, build_empty_board
from api.handler import DASHBOARD_ROUTES, lambda_handler
from common.models import ITEM_STATUSES, TASK_STATUSES, TaskBoardEntry
from scripts.local_tables import local_tables

EXPECTED_ITEM_STATUSES = [
    "pending_review",
    "open",
    "partially_assigned",
    "fulfilled",
    "expired",
    "rejected",
]
EXPECTED_TASK_STATUSES = [
    "proposed",
    "offered",
    "claimed",
    "picked_up",
    "delivered",
    "reassigning",
    "escalated",
    "cancelled",
]


def test_board_builder_has_every_status_group_empty() -> None:
    generated_at = datetime(2026, 12, 18, 21, 0, tzinfo=IST)
    board = build_empty_board(generated_at)
    payload = json.loads(board.model_dump_json())

    assert set(payload) == {"items", "tasks", "generatedAt"}
    assert ITEM_STATUSES == tuple(EXPECTED_ITEM_STATUSES)
    assert TASK_STATUSES == tuple(EXPECTED_TASK_STATUSES)
    assert list(payload["items"]) == EXPECTED_ITEM_STATUSES
    assert list(payload["tasks"]) == EXPECTED_TASK_STATUSES
    assert all(value == [] for value in payload["items"].values())
    assert all(value == [] for value in payload["tasks"].values())
    assert payload["generatedAt"] == "2026-12-18T21:00:00+05:30"


def test_board_never_emits_tokens_field() -> None:
    payload = json.loads(build_empty_board().model_dump_json())
    assert "tokens" not in payload
    assert "tokens" not in payload["tasks"]
    assert "tokens" not in json.dumps(payload)

    entry = TaskBoardEntry(
        taskId="tk_synthetic",
        offerId="it_offer",
        requestId="it_request",
        qty=1,
        attempt=1,
        status="proposed",
        version=1,
        tokens={"claim": "must-not-leak"},  # type: ignore[call-arg]
    )
    serialized = entry.model_dump(mode="json")
    assert "tokens" not in serialized
    assert "must-not-leak" not in json.dumps(serialized)


@pytest.fixture
def database():
    with local_tables() as db:
        yield db


def test_handler_get_board_returns_200_with_empty_board(database) -> None:
    response = lambda_handler(
        {
            "routeKey": "GET /board",
            "headers": {"x-coordinator-key": "local"},
            "rawPath": "/board",
            "requestContext": {"http": {"method": "GET"}},
        },
        None,
    )

    assert response["statusCode"] == 200
    assert response["headers"]["Content-Type"] == "application/json"
    payload = json.loads(response["body"])
    assert list(payload["items"]) == EXPECTED_ITEM_STATUSES
    assert list(payload["tasks"]) == EXPECTED_TASK_STATUSES
    assert all(value == [] for value in payload["items"].values())
    assert all(value == [] for value in payload["tasks"].values())
    assert payload["generatedAt"].endswith("+05:30")
    assert "tokens" not in response["body"]


def test_handler_get_board_without_route_key_falls_back_to_method_and_path(database) -> None:
    response = lambda_handler(
        {
            "headers": {"X-Coordinator-Key": "local"},
            "rawPath": "/board",
            "requestContext": {"http": {"method": "GET"}},
        },
        None,
    )
    assert response["statusCode"] == 200


@pytest.mark.parametrize("route", sorted(DASHBOARD_ROUTES))
def test_dashboard_rejects_missing_key(route: str) -> None:
    response = lambda_handler({"routeKey": route}, None)
    assert response["statusCode"] == 401
    assert json.loads(response["body"]) == {"error": "unauthorized"}


def test_handler_unknown_route_returns_404() -> None:
    response = lambda_handler({"routeKey": "POST /telegram/webhook"}, None)
    assert response["statusCode"] == 404
    assert json.loads(response["body"]) == {"error": "not_found"}
