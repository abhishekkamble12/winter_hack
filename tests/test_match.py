"""Tests for deterministic matching (POST /match/run)."""

from __future__ import annotations

from typing import Any

import pytest

from api.match import run_matching
from common.dynamo import put_item
from scripts.local_tables import local_tables


@pytest.fixture
def ddb_env():
    with local_tables() as client:
        yield client


def test_deterministic_matching_splits_across_offers(ddb_env: Any) -> None:
    put_item(
        ddb_env,
        "blanket-local-Items",
        {
            "itemId": "it_off_1",
            "type": "offer",
            "itemKind": "blanket",
            "qtyTotal": 15,
            "qtyRemaining": 15,
            "locationId": "loc_sector4_hall",
            "windowEnd": "2026-12-17T22:00:00+05:30",
            "status": "open",
            "version": 1,
        },
    )
    put_item(
        ddb_env,
        "blanket-local-Items",
        {
            "itemId": "it_off_2",
            "type": "offer",
            "itemKind": "blanket",
            "qtyTotal": 20,
            "qtyRemaining": 20,
            "locationId": "loc_dadar_station",
            "windowEnd": "2026-12-17T23:00:00+05:30",
            "status": "open",
            "version": 1,
        },
    )
    put_item(
        ddb_env,
        "blanket-local-Items",
        {
            "itemId": "it_req_1",
            "type": "request",
            "itemKind": "blanket",
            "qtyTotal": 25,
            "qtyRemaining": 25,
            "locationId": "loc_sector4_hall",
            "windowEnd": "2026-12-17T21:00:00+05:30",
            "status": "open",
            "version": 1,
        },
    )

    result = run_matching(client=ddb_env)
    proposals = result["proposals"]
    assert len(proposals) == 2
    assert proposals[0]["offerId"] == "it_off_1"
    assert proposals[0]["qty"] == 15
    assert proposals[1]["offerId"] == "it_off_2"
    assert proposals[1]["qty"] == 10
    assert proposals[0]["rationale"]["urgencyRank"] == 1
