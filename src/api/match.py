"""Deterministic matching: pair open/partially_assigned offers and requests into proposed Tasks."""

from __future__ import annotations

import math
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from common.config import get_table_name
from common.dynamo import get_dynamodb_client, put_item, rows_by_status
from parser.locations import get_approved_locations

IST = timezone(timedelta(hours=5, minutes=30), name="IST")


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.asin(math.sqrt(a)), 2)


def _query_by_status(ddb: Any, table_name: str, status: str) -> list[dict[str, Any]]:
    return list(rows_by_status(ddb, table_name, "status-window-index", status))


def _overlap(a, b):
    for left, right in ((a, b), (b, a)):
        start, end = left.get("windowStart"), right.get("windowEnd")
        if start and end and datetime.fromisoformat(start) > datetime.fromisoformat(end):
            return False
    return True


def run_matching(
    *,
    dry_run: bool = False,
    client: Any | None = None,
) -> dict[str, Any]:
    """Deterministically match open/partially_assigned offers and requests."""
    ddb = get_dynamodb_client(client)
    items_table = get_table_name("Items")
    tasks_table = get_table_name("Tasks")

    candidates = _query_by_status(ddb, items_table, "open") + _query_by_status(
        ddb, items_table, "partially_assigned"
    )
    offers = [
        it for it in candidates if it.get("type") == "offer" and int(it.get("qtyRemaining", 0)) > 0
    ]
    requests = [
        it
        for it in candidates
        if it.get("type") == "request" and int(it.get("qtyRemaining", 0)) > 0
    ]

    # Outstanding proposals already account for part of the available supply and demand.
    by_id = {row["itemId"]: row for row in candidates}
    for task in rows_by_status(ddb, tasks_table, "status-lease-index", "proposed"):
        for field in ("offerId", "requestId"):
            if task[field] in by_id:
                by_id[task[field]]["qtyRemaining"] -= task["qty"]

    # Requests count undelivered units. Exclude reservations only once, including
    # in-flight deliveries created before the request counter was introduced.
    for request in requests:
        request["qtyRemaining"] -= request.get("qtyReserved", 0)
    for state in ("offered", "claimed", "picked_up", "reassigning", "escalated"):
        for task in rows_by_status(ddb, tasks_table, "status-lease-index", state):
            if not task.get("demandReserved") and task["requestId"] in by_id:
                by_id[task["requestId"]]["qtyRemaining"] -= task["qty"]

    # Earliest deadline first, then largest outstanding request.
    requests.sort(
        key=lambda r: (str(r.get("windowEnd") or "9999"), -int(r["qtyRemaining"]), str(r["itemId"]))
    )
    offers.sort(key=lambda o: (str(o.get("windowEnd") or "9999"), str(o["itemId"])))

    loc_map = {loc.locationId: loc for loc in get_approved_locations()}
    offer_rem = {str(o["itemId"]): int(o["qtyRemaining"]) for o in offers}
    now_iso = datetime.now(IST).isoformat(timespec="seconds")

    proposals: list[dict[str, Any]] = []
    for urgency_rank, req in enumerate(requests, start=1):
        req_rem = int(req["qtyRemaining"])
        req_loc = loc_map.get(str(req.get("locationId") or ""))

        compatible = [
            o
            for o in offers
            if o.get("itemKind") == req.get("itemKind")
            and offer_rem[str(o["itemId"])] > 0
            and _overlap(o, req)
        ]

        def _offer_key(o: dict[str, Any], req_loc=req_loc) -> tuple[float, str]:
            off_loc = loc_map.get(str(o.get("locationId") or ""))
            dist = (
                _haversine_km(req_loc.lat, req_loc.lon, off_loc.lat, off_loc.lon)
                if req_loc and off_loc
                else 9999.0
            )
            return (dist, str(o["itemId"]))

        compatible.sort(key=_offer_key)

        for off in compatible:
            if req_rem <= 0:
                break
            off_id = str(off["itemId"])
            avail = offer_rem[off_id]
            if avail <= 0:
                continue
            qty = min(req_rem, avail)
            offer_rem[off_id] -= qty
            req_rem -= qty

            off_loc = loc_map.get(str(off.get("locationId") or ""))
            dist_km = (
                _haversine_km(req_loc.lat, req_loc.lon, off_loc.lat, off_loc.lon)
                if req_loc and off_loc
                else 0.0
            )
            task_id = f"tk_{uuid.uuid4().hex[:12]}"
            proposal = {
                "taskId": task_id,
                "offerId": off_id,
                "requestId": str(req["itemId"]),
                "qty": qty,
                "rationale": {
                    "distanceKm": dist_km,
                    "urgencyRank": urgency_rank,
                    "windowOverlap": True,
                },
            }
            proposals.append(proposal)

            if not dry_run:
                put_item(
                    ddb,
                    tasks_table,
                    {
                        "taskId": task_id,
                        "offerId": off_id,
                        "requestId": str(req["itemId"]),
                        "itemKind": str(off.get("itemKind", "blanket")),
                        "qty": qty,
                        "status": "proposed",
                        "claimedBy": None,
                        "attempt": 0,
                        "leaseExpiresAt": "~",  # Index unclaimed tasks until a real lease is set.
                        "offeredTo": [],
                        "tokens": {},
                        "createdAt": now_iso,
                        "updatedAt": now_iso,
                        "version": 1,
                    },
                )

    return {"proposals": proposals}
