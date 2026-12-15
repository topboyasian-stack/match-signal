#!/usr/bin/env python3
"""Regression tests for supported SportyBet tournament/event JSON shapes."""
from __future__ import annotations

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import virtual_lab_sync as sync  # noqa: E402

EVENT = {
    "eventId": "array-event-1",
    "estimateStartTime": 1797350400000,
    "homeTeamName": "Roma (PlayerA)",
    "awayTeamName": "Arsenal (PlayerB)",
    "matchStatus": "Not start",
    "markets": [
        {
            "id": "18",
            "name": "Over/Under",
            "specifier": "total=3.5",
            "outcomes": [
                {"id": "over", "name": "Over 3.5", "odds": 1.9, "isActive": 1},
                {"id": "under", "name": "Under 3.5", "odds": 1.9, "isActive": 1},
            ],
        }
    ],
}

NESTED = {
    "bizCode": 10000,
    "data": {
        "tournaments": [
            {"id": "t1", "name": "GT Leagues", "categoryName": "GT Sports League", "events": [EVENT]}
        ]
    },
}
GROUP_ARRAY = {
    "bizCode": 10000,
    "data": [
        {"id": "t1", "name": "GT Leagues", "categoryName": "GT Sports League", "events": [EVENT]}
    ],
}
FLAT_ARRAY = {
    "bizCode": 10000,
    "data": [
        {
            **EVENT,
            "tournamentName": "GT Leagues",
            "categoryName": "GT Sports League",
            "tournamentId": "t1",
            "categoryId": "c1",
        }
    ],
}
NESTED_EVENT_METADATA = {
    "eventId": "array-event-nested",
    "homeTeamName": "Inter (PlayerC)",
    "awayTeamName": "Chelsea (PlayerD)",
    "sport": {
        "category": {
            "id": "c2",
            "name": "GT Sports League",
            "tournament": {"id": "t2", "name": "GT Leagues"},
        }
    },
    "markets": EVENT["markets"],
}
FLAT_ARRAY_NESTED_METADATA = {"bizCode": 10000, "data": [NESTED_EVENT_METADATA]}


def test_shape(label: str, payload: dict, expected_id: str) -> None:
    pairs = sync.tournament_event_pairs(payload)
    assert len(pairs) == 1, f"{label}: expected one event, got {len(pairs)}"
    group, event = pairs[0]
    tournament = str(group.get("name") or event.get("tournamentName") or event.get("competition") or "")
    category = str(group.get("categoryName") or event.get("categoryName") or "")
    if not tournament and isinstance(event.get("sport"), dict):
        category_obj = event["sport"].get("category") or {}
        tournament_obj = category_obj.get("tournament") or {}
        tournament = str(tournament_obj.get("name") or "")
        category = str(category_obj.get("name") or category)
    normalized = {
        "product": sync.product_for(tournament, category, event.get("homeTeamName", ""), event.get("awayTeamName", "")) or "efootball_gt",
        "tournament": tournament,
        "category": category,
        "event_id": str(event.get("eventId") or event.get("event_id") or event.get("id") or ""),
        "tournament_id": str(group.get("id") or group.get("tournamentId") or event.get("tournamentId") or ""),
        "category_id": str(group.get("categoryId") or event.get("categoryId") or ""),
        "participant_1": str(event.get("homeTeamName") or ""),
        "participant_2": str(event.get("awayTeamName") or ""),
        "start_time_ms": event.get("estimateStartTime"),
        "match_status": event.get("matchStatus"),
        "markets": event.get("markets") or [],
    }
    compacted = sync.compact(normalized)
    assert compacted is not None, f"{label}: event was dropped"
    assert compacted["event_id"] == expected_id, f"{label}: wrong event ID"
    assert compacted["product"] == "efootball_gt", f"{label}: wrong product"
    assert compacted["competition"] == "GT Leagues", f"{label}: tournament metadata lost"
    assert len(compacted["markets"]) == 1, f"{label}: market rows lost"


def main() -> None:
    assert sync.compact([]) is None, "malformed proxy rows must be skipped rather than crashing the collector"
    test_shape("nested data.tournaments", NESTED, "array-event-1")
    test_shape("array of tournament groups", GROUP_ARRAY, "array-event-1")
    test_shape("flat event array", FLAT_ARRAY, "array-event-1")
    test_shape("flat event array with nested tournament metadata", FLAT_ARRAY_NESTED_METADATA, "array-event-nested")
    print("SportyBet feed shape tests passed: nested, grouped-array, and flat-array payloads.")


if __name__ == "__main__":
    main()
