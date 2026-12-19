"""Coordinator dashboard API."""

from __future__ import annotations

import hmac
import json
import os
import re
from typing import Any

from botocore.exceptions import ClientError

from api.board import read_board, read_stats
from api.dispatch import dispatch_task
from api.ingest import ingest_text
from api.match import run_matching
from api.proposals import edit_proposal
from api.review import review
from api.tasks import cancel_task, simulate_callback
from common.dynamo import get_dynamodb_client
from common.parameters import secret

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


def _execute(route, event, body):
    client = get_dynamodb_client()
    if route == "GET /board":
        return 200, read_board(client).model_dump(mode="json")
    if route == "GET /stats":
        return 200, read_stats(client).model_dump(mode="json")
    if route == "POST /ingest":
        text = body.get("text")
        if not isinstance(text, str) or not text.strip() or len(text) > 10000:
            return 422, {"error": "invalid_text"}
        return 200, ingest_text(text, client=client).model_dump(mode="json")
    if "/items/" in route:
        item_id = (event.get("pathParameters") or {}).get("itemId")
        if not item_id:
            match = re.fullmatch(r"/items/([^/]+)(?:/approve|/reject)?", event.get("rawPath", ""))
            if not match:
                return 400, {"error": "missing_item_id"}
            item_id = match[1]
        action = "edit" if route.startswith("PATCH") else route.split("/")[-1]
        return review(client, item_id, action, body)
    if route == "POST /match/run":
        dry = body.get("dryRun", False)
        if type(dry) is not bool:
            return 422, {"error": "invalid_dry_run"}
        return 200, run_matching(client=client, dry_run=dry)
    if route == "POST /telegram/webhook":
        return simulate_callback(client, body)
    if route in (
        "PATCH /tasks/{taskId}",
        "POST /tasks/{taskId}/dispatch",
        "POST /tasks/{taskId}/cancel",
    ):
        task_id = (event.get("pathParameters") or {}).get("taskId")
        if not task_id:
            match = re.fullmatch(r"/tasks/([^/]+)(?:/(dispatch|cancel))?", event.get("rawPath", ""))
            if not match:
                return 400, {"error": "missing_task_id"}
            task_id = match[1]
        if route.startswith("PATCH"):
            return edit_proposal(client, task_id, body)
        if route.endswith("/cancel"):
            return cancel_task(client, task_id)
        return dispatch_task(task_id, client=client)
    return 501, {"error": "not_implemented"}


def _response(code, payload):
    return {
        "statusCode": code,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(payload),
    }


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    route = _canonical_route(event)
    local_callback = (
        route == "POST /telegram/webhook"
        and os.getenv("LOCAL_SIMULATION") == "1"
        and not os.getenv("AWS_LAMBDA_FUNCTION_NAME")
    )
    if route not in DASHBOARD_ROUTES and not local_callback:
        return _response(404, {"error": "not_found"})
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    key = secret("COORDINATOR_KEY")
    supplied = headers.get("x-coordinator-key", "")
    if not key or not hmac.compare_digest(key.encode(), supplied.encode()):
        return _response(401, {"error": "unauthorized"})
    try:
        body = json.loads(event.get("body") or "{}")
        if not isinstance(body, dict):
            return _response(400, {"error": "invalid_body"})
        return _response(*_execute(route, event, body))
    except json.JSONDecodeError:
        return _response(400, {"error": "invalid_json"})
    except ValueError:
        return _response(422, {"error": "invalid_data"})
    except ClientError as exc:
        if exc.response["Error"]["Code"] in (
            "ConditionalCheckFailedException",
            "TransactionCanceledException",
        ):
            return _response(409, {"error": "conflict"})
        return _response(503, {"error": "database_unavailable"})
