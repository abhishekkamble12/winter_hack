"""Shared Lambda entry point for the coordinator HTTP API.

T01 implements GET /board and returns 501 for the remaining dashboard routes.
Telegram, parser, matcher, workflow, and auth behavior belong to later tickets.
"""

from __future__ import annotations

import re
from typing import Any

from api.board import build_empty_board
from common.models import ErrorResponse

DASHBOARD_ROUTES: frozenset[str] = frozenset(
    {
        "POST /ingest",
        "PATCH /items/{itemId}",
        "POST /items/{itemId}/approve",
        "POST /items/{itemId}/reject",
        "POST /match/run",
        "POST /tasks/{taskId}/dispatch",
        "PATCH /tasks/{taskId}",
        "POST /tasks/{taskId}/cancel",
        "GET /board",
        "GET /stats",
    }
)

_CONCRETE_ROUTE_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"^/items/[^/]+$"), "PATCH /items/{itemId}"),
    (re.compile(r"^/items/[^/]+/approve$"), "POST /items/{itemId}/approve"),
    (re.compile(r"^/items/[^/]+/reject$"), "POST /items/{itemId}/reject"),
    (re.compile(r"^/tasks/[^/]+/dispatch$"), "POST /tasks/{taskId}/dispatch"),
    (re.compile(r"^/tasks/[^/]+$"), "PATCH /tasks/{taskId}"),
    (re.compile(r"^/tasks/[^/]+/cancel$"), "POST /tasks/{taskId}/cancel"),
)

_STATIC_ROUTES: dict[tuple[str, str], str] = {
    ("POST", "/ingest"): "POST /ingest",
    ("POST", "/match/run"): "POST /match/run",
    ("GET", "/board"): "GET /board",
    ("GET", "/stats"): "GET /stats",
}


def _canonical_route(event: dict[str, Any]) -> str:
    route_key = event.get("routeKey")
    if isinstance(route_key, str) and route_key.strip():
        return route_key.strip()

    request_context = event.get("requestContext")
    http_context = request_context.get("http") if isinstance(request_context, dict) else None
    method = http_context.get("method") if isinstance(http_context, dict) else None
    if not isinstance(method, str):
        method = event.get("httpMethod")
    if not isinstance(method, str):
        return ""

    path = event.get("rawPath") or event.get("path") or "/"
    if not isinstance(path, str):
        return ""
    method = method.upper()
    normalized_path = "/" + path.strip("/") if path.strip("/") else "/"

    static_route = _STATIC_ROUTES.get((method, normalized_path))
    if static_route is not None:
        return static_route
    for pattern, route in _CONCRETE_ROUTE_PATTERNS:
        if pattern.match(normalized_path) and route.startswith(f"{method} "):
            return route
    return f"{method} {normalized_path}"


def _json_response(status_code: int, body: str) -> dict[str, Any]:
    return {
        "statusCode": status_code,
        "headers": {"Content-Type": "application/json"},
        "body": body,
    }


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Handle API Gateway HTTP API v2 events."""
    del context
    route = _canonical_route(event)

    if route == "GET /board":
        board = build_empty_board()
        return _json_response(200, board.model_dump_json())

    if route in DASHBOARD_ROUTES:
        return _json_response(
            501, ErrorResponse(error="not_implemented").model_dump_json(exclude_none=True)
        )

    return _json_response(404, ErrorResponse(error="not_found").model_dump_json(exclude_none=True))
