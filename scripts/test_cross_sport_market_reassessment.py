#!/usr/bin/env python3
"""Regression tests for cross-sport market reassessment."""
from __future__ import annotations

import json
import math
import random
import string
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cross_sport_market_reassessment as reassessment
import sync_cross_sport_private_evidence as evidence_sync
import settle_tennis_history as tennis_settlement
from fixture_primary_prediction_ledger import build_fixture_ledger, merge_primary_ledger, primary_summary


class FakeCore:
    MIN_PROB = 0.60

    @staticmethod
    def load(path, default=None):
        return [] if default is None else default

    @staticmethod
    def within_builder_horizon(row, now):
        try:
            start = datetime.fromisoformat(str(row["start_time"]).replace("Z", "+00:00"))
            if start.tzinfo is None:
                start = start.replace(tzinfo=timezone.utc)
            minutes = (start.astimezone(timezone.utc) - now).total_seconds() / 60
            return 0 < minutes <= 720
        except (KeyError, TypeError, ValueError):
            return False


def sample_football(now, *, quote_age_seconds=0, include_btts=True, include_double_chance=True):
    fetched = (now - timedelta(seconds=quote_age_seconds)).isoformat()
    markets = [
        {
            "id": "1",
            "name": "1X2",
            "line": None,
            "outcomes": [
                {"id": "home-id", "name": "Home", "odds": 2.0},
                {"id": "draw-id", "name": "Draw", "odds": 3.2},
                {"id": "away-id", "name": "Away", "odds": 4.0},
            ],
        },
        {
            "id": "18",
            "name": "Total Goals",
            "line": 2.5,
            "outcomes": [
                {"id": "over-id", "name": "Over 2.5", "odds": 2.05},
                {"id": "under-id", "name": "Under 2.5", "odds": 1.75},
            ],
        },
    ]
    if include_btts:
        markets.append({
            "id": "29",
            "name": "Both Teams To Score",
            "line": None,
            "outcomes": [
                {"id": "btts-yes-id", "name": "Yes", "odds": 1.70},
                {"id": "btts-no-id", "name": "No", "odds": 2.10},
            ],
        })
    if include_double_chance:
        markets.append({
            "id": "26",
            "name": "Double Chance",
            "line": None,
            "outcomes": [
                {"id": "dc-1x-id", "name": "1X", "odds": 1.30},
                {"id": "dc-12-id", "name": "12", "odds": 1.38},
                {"id": "dc-x2-id", "name": "X2", "odds": 1.65},
            ],
        })
    return {
        "sport": "football",
        "event_id": "football-test-1",
        "start_time": (now + timedelta(hours=2)).isoformat(),
        "player_1": "Team Alpha",
        "player_2": "Team Beta",
        "league": "Test League",
        "pick": "p1",
        "probabilities": {"p1": 0.50, "draw": 0.20, "p2": 0.30},
        "expected_goals": {"p1": 1.8, "p2": 1.2, "total": 3.0},
        "markets": {
            "over_under": {"line": 2.5, "over": 0.58, "under": 0.42},
            "btts": {"yes": 0.62, "no": 0.38},
        },
        "sportybet_winner_odds": {"p1": 2.0, "draw": 3.2, "p2": 4.0, "market_id": "1"},
        "sportybet_total_games_odds": [
            {"line": 2.5, "over": 2.05, "under": 1.75, "market_id": "18"},
            {"line": 3.0, "over": 2.15, "under": 1.70, "market_id": "18"},
        ],
        "sportybet_market": {
            "available": True,
            "event_id": "sporty-event-1",
            "fetched_at": fetched,
            "winner": {"market_id": "1"},
            "markets": markets,
        },
        "market_odds_timestamp": fetched,
        "odds_timestamp": fetched,
        "data_quality": 0.9,
        "uncertainty": 0.1,
        "model": "test independent model",
    }


class CrossSportReassessmentTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 11, 6, 12, 0, tzinfo=timezone.utc)
        reassessment._RUN_OPTIONS.clear()

    def test_fixture_primary_is_single_frozen_pick_and_alternatives_do_not_replace_it(self):
        rows = [
            {"sport": "football", "event_id": "evt-1", "pick": "p1", "probabilities": {"p1": 0.61}, "start_time": (self.now + timedelta(hours=1)).isoformat()},
            {"sport": "football", "event_id": "evt-1", "primary_market": "total_goals", "primary_pick": "over", "primary_probability": 0.72, "start_time": (self.now + timedelta(hours=1)).isoformat()},
            {"sport": "tennis", "event_id": "evt-2", "pick": "p1", "probabilities": {"p1": 0.66}, "start_time": (self.now + timedelta(hours=1)).isoformat()},
            {"sport": "virtual", "event_id": "evt-3", "pick": "over", "start_time": (self.now + timedelta(hours=1)).isoformat()},
        ]
        ledger = build_fixture_ledger(rows, self.now)
        by_event = {x["event_id"]: x for x in ledger}
        self.assertEqual(by_event["evt-1"]["primary_status"], "UNCLASSIFIED")
        self.assertEqual(by_event["evt-2"]["primary_market"], "winner")
        self.assertEqual(by_event["evt-3"]["primary_status"], "UNCLASSIFIED")
        self.assertEqual(primary_summary(ledger)["fixture_count"], 3)

    def test_primary_ledger_never_overwrites_an_existing_frozen_prediction(self):
        original = build_fixture_ledger([{"sport": "football", "event_id": "evt", "pick": "p1", "probabilities": {"p1": 0.7}}], self.now)
        changed = build_fixture_ledger([{"sport": "football", "event_id": "evt", "pick": "p2", "probabilities": {"p2": 0.8}}], self.now)
        merged = merge_primary_ledger(original, changed, lambda *_: None, {}, self.now)
        self.assertEqual(merged[0]["primary_pick"], "p1")
        self.assertEqual(merged[0]["primary_status"], "FROZEN")

    def test_raw_reassessment_artifacts_are_routed_to_ignored_private_store(self):
        private_dir = reassessment.DATA / "calibration_private"
        self.assertEqual(reassessment.OUTPUT.parent, private_dir)
        self.assertEqual(reassessment.HISTORY_OUTPUT.parent, private_dir)
        self.assertEqual(reassessment.REVISION_PATH.parent, private_dir)
        self.assertNotEqual(reassessment.OUTPUT.parent, reassessment.DATA)
        self.assertNotEqual(reassessment.HISTORY_OUTPUT.parent, reassessment.DATA)

    def test_poisson_recalculates_half_line_and_rejects_push_line(self):
        self.assertAlmostEqual(reassessment._poisson_over_probability(3.0, 2.5), 0.5768099, places=5)
        self.assertIsNone(reassessment._poisson_over_probability(3.0, 2.0))

    def test_football_evaluates_winner_totals_btts_and_double_chance_alternatives(self):
        row = sample_football(self.now)
        active, audit = reassessment._football_options(FakeCore(), self.now, [row])
        audit_markets = {candidate["builder_market"] for candidate in audit}
        self.assertTrue({"1X2", "total_goals", "btts", "double_chance"}.issubset(audit_markets))
        # The model is below the 0.60 floor on all winner outcomes and the 2.5 over line;
        # higher-probability BTTS/double-chance options are retained only with exact IDs.
        active_keys = {(x["builder_market"], x["builder_pick"]) for x in active}
        self.assertIn(("btts", "yes"), active_keys)
        self.assertIn(("double_chance", "1x"), active_keys)
        self.assertIn(("double_chance", "12"), active_keys)
        self.assertNotIn(("total_goals", "over"), active_keys)
        for candidate in active:
            self.assertTrue(candidate.get("sportybet_market_id"))
            self.assertTrue(candidate.get("sportybet_outcome_id"))
            self.assertTrue(candidate.get("reassessment_market_rows"))

    def test_alternative_preview_covers_24h_without_expanding_ticket_builder(self):
        row = sample_football(self.now)
        row["start_time"] = (self.now + timedelta(hours=13)).isoformat()
        self.assertTrue(reassessment._within_alternative_horizon(row, self.now))
        self.assertFalse(FakeCore.within_builder_horizon(row, self.now))

        active, audit = reassessment._football_options(FakeCore(), self.now, [row])
        self.assertTrue(active, "fresh exact-quote alternatives should be evaluated for a 13-hour fixture")
        self.assertTrue(audit)
        self.assertEqual(reassessment._builder_horizon_candidates(FakeCore(), active, self.now), [],
                         "the 12-hour accumulator Builder must not receive 13-hour candidates")

    def test_outside_builder_horizon_alt_is_published_as_alternative_only(self):
        row = sample_football(self.now)
        row["start_time"] = (self.now + timedelta(hours=13)).isoformat()
        row.update({
            "builder_market": "total_goals",
            "builder_pick": "under",
            "builder_probability": 0.72,
            "line": 2.5,
            "sportybet_market_id": "18",
            "sportybet_event_id": "sporty-event-1",
            "sportybet_outcome_id": "under-id",
            "reassessment_market_rows": [{"side": "over", "odds": 2.05}, {"side": "under", "odds": 1.75}],
            "market_reassessment": {"status": "EXACT_CURRENT_MARKET_ALTERNATIVE"},
        })

        class AuditCore(FakeCore):
            @staticmethod
            def market_rows(candidate):
                return candidate.get("reassessment_market_rows") or []

            @staticmethod
            def make_leg(candidate):
                return {"builder_eligible": True, "status": "PASS_EXISTING_BUILDER_GATES"}

        record = reassessment._make_audit_record(AuditCore(), row, self.now)
        self.assertEqual(record["candidate_status"], "ALTERNATIVE_ONLY_OUTSIDE_BUILDER_HORIZON")
        self.assertTrue(record["fresh_exact_quote"])
        self.assertTrue(record["alternative_only"])
        self.assertFalse(record["passed_builder_gates"])
        self.assertFalse(record["in_builder_pool"])
        self.assertEqual(record["primary_prediction_id"], reassessment.hashlib.sha256(b"football|football-test-1").hexdigest()[:24])

    def test_partial_1x2_price_pair_is_not_promoted_as_an_alternative(self):
        row = sample_football(self.now, include_btts=False, include_double_chance=False)
        row["sportybet_winner_odds"].pop("draw")
        active, audit = reassessment._football_options(FakeCore(), self.now, [row])
        self.assertTrue(any(x["builder_market"] == "1X2" for x in audit))
        self.assertFalse(any(x["builder_market"] == "1X2" for x in active))

    def test_integer_total_lines_are_never_substituted_for_half_lines(self):
        row = sample_football(self.now)
        active, audit = reassessment._football_options(FakeCore(), self.now, [row])
        total_candidates = [x for x in audit if x["builder_market"] == "total_goals"]
        self.assertTrue(total_candidates)
        self.assertTrue(all(abs(float(x["line"]) - round(float(x["line"]))) > 1e-9 for x in total_candidates))

    def test_stale_quotes_are_audited_but_never_enter_the_active_candidate_pool(self):
        row = sample_football(self.now, quote_age_seconds=901)
        active, audit = reassessment._football_options(FakeCore(), self.now, [row])
        self.assertTrue(audit)
        self.assertEqual(active, [])

    def test_missing_exact_outcome_identifier_blocks_booking_candidate(self):
        row = sample_football(self.now)
        for market in row["sportybet_market"]["markets"]:
            for outcome in market["outcomes"]:
                outcome["id"] = ""
        active, audit = reassessment._football_options(FakeCore(), self.now, [row])
        self.assertTrue(audit)
        self.assertEqual(active, [])

    def test_research_alternatives_survive_missing_live_market_definitions_but_cannot_be_booked(self):
        row = sample_football(self.now)
        row["sportybet_market"]["available"] = False
        row["sportybet_market"]["markets"] = []
        # Even an apparently recent old timestamp and cached odds must not leak into
        # research-only candidates when the exact live market snapshot is unavailable.
        row["market_odds_timestamp"] = self.now.isoformat()
        row["odds_timestamp"] = self.now.isoformat()
        active, audit = reassessment._football_options(FakeCore(), self.now, [row])

        self.assertEqual(active, [], "model-only alternatives must never enter the active Builder pool")
        self.assertTrue(audit, "existing model probabilities must still yield research alternatives")
        research = [
            item for item in audit
            if (item.get("market_reassessment") or {}).get("status") == "RESEARCH_ONLY_NO_LIVE_QUOTE"
        ]
        self.assertTrue(research)
        self.assertTrue(any(item["builder_market"] == "1X2" for item in research))
        self.assertTrue(any(item["builder_market"] == "btts" and item["builder_pick"] == "yes" for item in research))
        self.assertTrue(any(item["builder_market"] == "double_chance" and item["builder_pick"] == "1x" for item in research))
        self.assertTrue(any(item["builder_market"] == "total_goals" and item.get("line") == 2.5 for item in research))
        self.assertTrue(any(item["builder_probability"] >= FakeCore.MIN_PROB for item in research))

        for item in research:
            self.assertIsNone(item.get("bookmaker_odds"))
            self.assertEqual(item.get("reassessment_market_rows"), [])
            self.assertIsNone(item.get("sportybet_event_id"))
            self.assertIsNone(item.get("sportybet_market_id"))
            self.assertIsNone(item.get("sportybet_outcome_id"))
            self.assertFalse(item.get("bookable"))
            self.assertFalse(item.get("qualification_allowed"))
            self.assertFalse(item["market_reassessment"].get("current_price_available"))

        class AuditCore(FakeCore):
            @staticmethod
            def market_rows(candidate):
                return candidate.get("reassessment_market_rows") or []

            @staticmethod
            def make_leg(candidate):
                # Deliberately simulate a permissive downstream leg builder.
                return {"builder_eligible": True, "status": "PASS_EXISTING_BUILDER_GATES"}

        supported = next(item for item in research if item["builder_probability"] >= FakeCore.MIN_PROB)
        record = reassessment._make_audit_record(AuditCore(), supported, self.now)
        self.assertEqual(record["candidate_status"], "RESEARCH_ONLY_NO_LIVE_QUOTE")
        self.assertFalse(record["fresh_exact_quote"])
        self.assertFalse(record["passed_builder_gates"])
        self.assertFalse(record["in_builder_pool"])
        self.assertFalse(record["bookable"])
        self.assertTrue(record["research_only"])

        current_rows = reassessment._current_research_candidates([record])
        self.assertEqual(len(current_rows), 1, "current model-only alternatives must be exported separately from quote history")
        current = current_rows[0]
        self.assertEqual(current["candidate_status"], "RESEARCH_ONLY_NO_LIVE_QUOTE")
        self.assertEqual(current["sport"], "football")
        self.assertFalse(current["bookable"])
        self.assertFalse(current["qualification_allowed"])
        self.assertFalse(current["fresh_exact_quote"])
        for field in (
            "bookmaker_odds", "quote_timestamp", "market_odds_timestamp", "odds_timestamp",
            "sportybet_event_id", "sportybet_market_id", "sportybet_outcome_id",
            "sportybet_outcome_name", "sportybet_specifier",
        ):
            self.assertIsNone(current[field], f"research export must strip {field}")

        synced, revision = evidence_sync._validate_current_research_artifact({
            "generated_at": self.now.isoformat(),
            "current_research_candidates_generated_at": self.now.isoformat(),
            "current_research_candidates": current_rows,
        })
        self.assertEqual(synced, current_rows)
        self.assertEqual(revision, self.now.isoformat())
        invalid = dict(current)
        invalid["bookmaker_odds"] = 1.91
        with self.assertRaisesRegex(RuntimeError, "Unsafe or malformed"):
            evidence_sync._validate_current_research_artifact({
                "generated_at": self.now.isoformat(),
                "current_research_candidates_generated_at": self.now.isoformat(),
                "current_research_candidates": [invalid],
            })

    def test_tennis_winner_alternatives_survive_missing_live_market_definitions_but_cannot_be_booked(self):
        row = {
            "sport": "tennis",
            "event_id": "tennis-test-1",
            "start_time": (self.now + timedelta(hours=2)).isoformat(),
            "player_1": "Player Alpha",
            "player_2": "Player Beta",
            "league": "Test Tournament",
            "calibrated_probabilities": {"p1": 0.72, "p2": 0.28},
            "sportybet_winner_odds": {"p1": 1.45, "p2": 2.55},
            "sportybet_market": {
                "available": False,
                "event_id": "old-provider-event-id",
                "fetched_at": self.now.isoformat(),
                "markets": [],
            },
            "sportybet_event_id": "old-provider-event-id",
            "sportybet_market_id": "186",
            "sportybet_outcome_id": "old-outcome-id",
            "market_odds_timestamp": self.now.isoformat(),
            "odds_timestamp": self.now.isoformat(),
            "model": "test independent tennis model",
        }
        active, audit = reassessment._tennis_options(FakeCore(), self.now, [row], [])
        self.assertEqual(active, [])
        research = [
            item for item in audit
            if (item.get("market_reassessment") or {}).get("status") == "RESEARCH_ONLY_NO_LIVE_QUOTE"
        ]
        self.assertEqual({item["builder_pick"] for item in research if item["builder_market"] == "winner"}, {"p1", "p2"})
        for item in research:
            self.assertIsNone(item.get("bookmaker_odds"))
            self.assertIsNone(item.get("sportybet_event_id"))
            self.assertIsNone(item.get("sportybet_market_id"))
            self.assertIsNone(item.get("sportybet_outcome_id"))
            self.assertFalse(item.get("bookable"))
            self.assertFalse(item.get("qualification_allowed"))


    def test_tennis_set_winner_research_publishes_set_one_and_two_separately(self):
        row = {
            "sport": "tennis",
            "event_id": "tennis-set-research",
            "start_time": (self.now + timedelta(hours=2)).isoformat(),
            "player_1": "Player Alpha",
            "player_2": "Player Beta",
            "analytics": {"set_win_prob": {"p1": 0.5772, "p2": 0.4228}},
            "probabilities": {"p1": 0.6149, "p2": 0.3851},
        }
        options = reassessment._tennis_research_options(row)
        set_rows = [item for item in options if item.get("builder_market") == "set_winner"]
        self.assertEqual({item.get("set_number") for item in set_rows}, {1, 2})
        self.assertEqual(
            {item.get("set_number") for item in reassessment._dedupe_candidates(set_rows)},
            {1, 2},
            "generic candidate deduplication must not collapse Set 1 and Set 2",
        )
        self.assertEqual({item.get("builder_pick") for item in set_rows}, {"p1"})
        self.assertTrue(all(abs(item["builder_probability"] - 0.5772) < 1e-9 for item in set_rows))
        self.assertTrue(all("stationary" in item["market_reassessment"]["model_probability_source"] for item in set_rows))

        records = [reassessment._make_audit_record(FakeCore(), item, self.now) for item in set_rows]
        published = reassessment._current_research_candidates(records)
        self.assertEqual({item.get("set_number") for item in published}, {1, 2})
        self.assertTrue(all(item["market"] == "set_winner" for item in published))
        self.assertTrue(all(item["bookmaker_odds"] is None and item["sportybet_market_id"] is None for item in published))

    def test_tennis_set_winner_uses_exact_market_202_scope_without_qualifying_builder(self):
        fetched = (self.now - timedelta(seconds=30)).isoformat()
        row = {
            "sport": "tennis",
            "event_id": "tennis-set-live",
            "start_time": (self.now + timedelta(hours=2)).isoformat(),
            "player_1": "Player Alpha",
            "player_2": "Player Beta",
            "probabilities": {"p1": 0.6149, "p2": 0.3851},
            "analytics": {"set_win_prob": {"p1": 0.5772, "p2": 0.4228}},
            "sportybet_market": {
                "available": True,
                "event_id": "sr:match:tennis-set-live",
                "fetched_at": fetched,
                "markets": [
                    {"id": "202", "desc": "1st Set Winner", "specifier": "setnr=1", "status": "0",
                     "outcomes": [{"id": "s1-a", "name": "Player Alpha", "odds": 1.82, "isActive": 1},
                                  {"id": "s1-b", "name": "Player Beta", "odds": 2.02, "isActive": 1}]},
                    {"id": "202", "desc": "2nd Set Winner", "specifier": "setnr=2", "status": "0",
                     "outcomes": [{"id": "s2-a", "name": "Player Alpha", "odds": 1.86, "isActive": 1},
                                  {"id": "s2-b", "name": "Player Beta", "odds": 1.98, "isActive": 1}]},
                ],
            },
            "sportybet_event_id": "sr:match:tennis-set-live",
            "market_odds_timestamp": fetched,
            "odds_timestamp": fetched,
            "model": "test tennis model",
        }
        active, audit = reassessment._tennis_options(FakeCore(), self.now, [row], [])
        self.assertEqual(active, [], "set winners must remain outside the automatic Builder pool")
        set_rows = [item for item in audit if item.get("builder_market") == "set_winner"]
        self.assertEqual({item.get("set_number") for item in set_rows}, {1, 2})
        self.assertEqual(len(set_rows), 4, "both live player outcomes should be retained for both exact set markets")
        by_scope = {(item["set_number"], item["builder_pick"]): item for item in set_rows}
        self.assertEqual(by_scope[(1, "p1")]["sportybet_specifier"], "setnr=1")
        self.assertEqual(by_scope[(2, "p1")]["sportybet_specifier"], "setnr=2")
        self.assertEqual(by_scope[(1, "p1")]["sportybet_outcome_id"], "s1-a")
        self.assertEqual(by_scope[(2, "p2")]["sportybet_outcome_id"], "s2-b")
        class FakeTennisCore(FakeCore):
            @staticmethod
            def market_rows(candidate):
                return candidate.get("reassessment_market_rows", [])

            @staticmethod
            def make_leg(candidate):
                return {"builder_eligible": True, "status": "VALUE_RESEARCH_CANDIDATE"}

        for item in set_rows:
            record = reassessment._make_audit_record(FakeTennisCore(), item, self.now)
            self.assertFalse(record["bookable"])
            self.assertFalse(record["qualification_allowed"])
            self.assertFalse(record["passed_builder_gates"])
            self.assertTrue(record["fresh_exact_quote"])

    def test_tennis_set_winner_never_borrows_the_other_sets_market_specifier(self):
        fetched = self.now.isoformat()
        row = {
            "sport": "tennis", "event_id": "tennis-set-mismatch",
            "start_time": (self.now + timedelta(hours=2)).isoformat(),
            "player_1": "Player Alpha", "player_2": "Player Beta",
            "analytics": {"set_win_prob": {"p1": 0.57, "p2": 0.43}},
            "sportybet_market": {"available": True, "event_id": "sr:match:mismatch", "fetched_at": fetched,
                "markets": [{"id": "202", "desc": "1st Set Winner", "specifier": "setnr=1", "status": "0",
                    "outcomes": [{"id": "a", "name": "Player Alpha", "odds": 1.9},
                                 {"id": "b", "name": "Player Beta", "odds": 1.9}]}]},
            "sportybet_event_id": "sr:match:mismatch", "market_odds_timestamp": fetched,
        }
        _, audit = reassessment._tennis_options(FakeCore(), self.now, [row], [])
        exact = [item for item in audit if item.get("builder_market") == "set_winner" and item.get("sportybet_outcome_id")]
        self.assertEqual({item["set_number"] for item in exact}, {1})
        self.assertFalse(any(item["set_number"] == 2 for item in exact))

    def test_tennis_set_winner_settlement_uses_player_identity_not_competitor_order(self):
        row = {
            "player_1": "Player Two",
            "player_2": "Player One",
            "analytics": {"total_games": {"line": 22.5}, "pick": "over"},
        }
        competition = {
            "status": {"type": {"completed": True}},
            "competitors": [
                {"athlete": {"displayName": "Player One"}, "winner": True,
                 "linescores": [{"value": 6}, {"value": 4}]},
                {"athlete": {"displayName": "Player Two"},
                 "linescores": [{"value": 3}, {"value": 6}]},
            ],
        }
        self.assertTrue(tennis_settlement.settle_row(row, competition))
        self.assertEqual(row["actual_markets"]["set_winners"], [
            {"set_number": 1, "winner": "p2"},
            {"set_number": 2, "winner": "p1"},
        ])

    def test_set_winner_audit_settles_only_its_selected_set(self):
        source = {
            "actual_markets": {
                "set_winners": [
                    {"set_number": 1, "winner": "p1"},
                    {"set_number": 2, "winner": "p2"},
                ]
            },
            "settled_at": self.now.isoformat(),
        }
        first = reassessment._settle_result({
            "sport": "tennis", "event_id": "tennis-set", "market": "set_winner",
            "set_number": 1, "pick": "p1",
        }, {("tennis", "tennis-set"): source})
        second = reassessment._settle_result({
            "sport": "tennis", "event_id": "tennis-set", "market": "set_winner",
            "set_number": 2, "pick": "p1",
        }, {("tennis", "tennis-set"): source})
        self.assertEqual(first["settlement_result"], "yes")
        self.assertEqual(second["settlement_result"], "no")

    def test_future_quote_timestamp_fails_closed(self):
        row = sample_football(self.now, quote_age_seconds=0)
        future = self.now + timedelta(seconds=5)
        row["market_odds_timestamp"] = future.isoformat()
        fresh, age, stamp = reassessment._fresh_quote(row, self.now)
        self.assertFalse(fresh)
        self.assertLess(age, 0)
        self.assertEqual(stamp, future.isoformat())

    def test_nba_quote_timestamp_is_supported_by_common_freshness_check(self):
        row = {
            "quote_timestamp": (self.now - timedelta(seconds=30)).isoformat(),
            "sport": "basketball",
            "market_id": "225",
            "line": 226.5,
        }
        fresh, age, stamp = reassessment._fresh_quote(row, self.now)
        self.assertTrue(fresh)
        self.assertEqual(age, 30.0)
        self.assertEqual(stamp, row["quote_timestamp"])

    def test_decorated_alternative_preserves_primary_pick_market_and_probability(self):
        row = sample_football(self.now)
        market = row["sportybet_market"]["markets"][0]
        candidate = reassessment._decorate_candidate(
            row, sport="football", market="total_goals", side="under",
            probability=0.72, market_obj=market,
            odds_rows=[{"side": "over", "odds": 2.05}, {"side": "under", "odds": 1.75}],
            line=2.5, outcome={"id": "under-id", "name": "Under 2.5", "odds": 1.75},
            model_source="test market alternative",
        )
        self.assertEqual(candidate["builder_pick"], "under")
        self.assertEqual(candidate["original_primary_pick"], "p1")
        self.assertEqual(candidate["original_primary_market"], "winner")
        self.assertEqual(candidate["original_primary_probability"], 0.50)
        self.assertEqual(candidate.get("original_primary_line"), row.get("line"))

    def test_virtual_wrapper_preserves_builder_signature_and_primary_comparison_metadata(self):
        old = reassessment._ORIGINALS.get("virtual_candidates")
        try:
            candidate = {
                "sport": "virtual", "event_id": "virtual-1",
                "builder_market": "virtual_total", "pick": "over",
                "source_model_pick": "over", "line": 8.5,
                "probabilities": {"over": 0.57, "under": 0.43},
            }
            reassessment._ORIGINALS["virtual_candidates"] = lambda now: [candidate]
            reassessment._RUN_OPTIONS.clear()
            result = reassessment._virtual_options(self.now)
            self.assertEqual(result, [candidate], "the existing Builder-facing return shape must not change")
            self.assertEqual(len(reassessment._RUN_OPTIONS), 1)
            recorded = reassessment._RUN_OPTIONS[0]
            self.assertEqual(recorded["original_primary_pick"], "over")
            self.assertEqual(recorded["original_primary_market"], "virtual_total")
            self.assertEqual(recorded["original_primary_line"], 8.5)
            self.assertEqual(recorded["original_primary_probability"], 0.57)
            self.assertEqual(candidate.get("original_primary_pick"), None, "metadata must not mutate the core candidate object")
        finally:
            if old is None:
                reassessment._ORIGINALS.pop("virtual_candidates", None)
            else:
                reassessment._ORIGINALS["virtual_candidates"] = old

    def test_private_kv_capacity_stays_below_provider_value_limit(self):
        self.assertEqual(evidence_sync.MAX_BYTES, 24 * 1024 * 1024)
        self.assertLess(evidence_sync.MAX_BYTES, 25 * 1024 * 1024)

    def test_private_evidence_restore_failure_is_fatal_and_does_not_fabricate_an_empty_ledger(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            history = root / "history.json"
            revision = root / "revision"
            namespace = root / "namespace"
            with (
                patch.object(evidence_sync, "PRIVATE_DIR", root),
                patch.object(evidence_sync, "HISTORY_PATH", history),
                patch.object(evidence_sync, "REVISION_PATH", revision),
                patch.object(evidence_sync, "NAMESPACE_PATH", namespace),
                patch.object(evidence_sync, "_resolve_namespace_id", side_effect=RuntimeError("simulated Cloudflare outage")),
            ):
                result = evidence_sync.restore()
            self.assertEqual(result, 1, "a failed remote restore must fail the scheduled refresh")
            self.assertEqual(revision.read_text(encoding="utf-8").strip(), "unavailable")
            self.assertEqual(namespace.read_text(encoding="utf-8").strip(), "unavailable")
            self.assertFalse(history.exists(), "a failed restore must not fabricate a valid-looking empty ledger")

    def test_private_evidence_publish_without_restore_is_fatal(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            revision = root / "revision"
            namespace = root / "namespace"
            revision.write_text("unavailable\n", encoding="utf-8")
            namespace.write_text("unavailable\n", encoding="utf-8")
            with (
                patch.object(evidence_sync, "PRIVATE_DIR", root),
                patch.object(evidence_sync, "REVISION_PATH", revision),
                patch.object(evidence_sync, "NAMESPACE_PATH", namespace),
            ):
                self.assertEqual(evidence_sync.publish(), 1)

    def test_private_evidence_revision_conflict_is_fatal_instead_of_green(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            revision = root / "revision"
            namespace = root / "namespace"
            revision.write_text("expected-revision\n", encoding="utf-8")
            namespace.write_text("test-namespace\n", encoding="utf-8")
            with (
                patch.object(evidence_sync, "PRIVATE_DIR", root),
                patch.object(evidence_sync, "REVISION_PATH", revision),
                patch.object(evidence_sync, "NAMESPACE_PATH", namespace),
                patch.object(evidence_sync, "_kv_get", return_value={"updated_at": "newer-revision", "records": []}),
            ):
                self.assertEqual(evidence_sync.publish(), 1, "a revision conflict must fail and retry on a later scheduled run")

    def test_primary_ledger_rewrite_uses_real_newline_not_literal_backslash_n(self):
        source = (Path(reassessment.__file__)).read_text(encoding="utf-8")
        self.assertIn('HISTORY_OUTPUT.write_text(json.dumps(history_payload, indent=2, ensure_ascii=False) + "\\n", encoding="utf-8")', source)
        self.assertNotIn('HISTORY_OUTPUT.write_text(json.dumps(history_payload, indent=2, ensure_ascii=False) + "\\\\n", encoding="utf-8")', source)

    def _history_observation(self, *, odds=1.90, quote_time=None, event_id="evt-retention", probability=0.61):
        quote_time = quote_time or self.now.isoformat()
        row = {
            "sport": "football",
            "event_id": event_id,
            "start_time": (self.now + timedelta(hours=1)).isoformat(),
            "market": "total_goals",
            "line": 2.5,
            "pick": "over",
            "model_probability": probability,
            "bookmaker_odds": odds,
            "model_source": "retention regression model",
            "quote_timestamp": quote_time,
            "fresh_exact_quote": True,
            "sportybet_market_id": "18",
            "sportybet_specifier": "total=2.5",
            "sportybet_outcome_id": "over-outcome",
        }
        row["snapshot_id"] = reassessment._fingerprint(row)
        return row

    def test_append_history_skips_unchanged_quote_when_timestamp_advances(self):
        with tempfile.TemporaryDirectory(dir=reassessment.ROOT) as temp:
            root = Path(temp)
            history = root / "history.json"
            with (
                patch.object(reassessment, "PRIVATE_DIR", root),
                patch.object(reassessment, "HISTORY_OUTPUT", history),
                patch.object(reassessment, "_settlement_index", return_value={}),
            ):
                first = self._history_observation()
                initial = reassessment._append_history([first], self.now)
                later_now = self.now + timedelta(minutes=15)
                unchanged = self._history_observation(
                    odds=1.90,
                    probability=0.61,
                    quote_time=(self.now + timedelta(minutes=14)).isoformat(),
                )
                second = reassessment._append_history([unchanged], later_now)
                payload = json.loads(history.read_text(encoding="utf-8"))

        self.assertEqual(initial["new_snapshots_added"], 1)
        self.assertEqual(second["new_snapshots_added"], 0)
        self.assertEqual(second["unchanged_snapshots_skipped"], 1)
        self.assertEqual(len(payload["records"]), 1)

    def test_append_history_keeps_material_price_movement(self):
        with tempfile.TemporaryDirectory(dir=reassessment.ROOT) as temp:
            root = Path(temp)
            history = root / "history.json"
            with (
                patch.object(reassessment, "PRIVATE_DIR", root),
                patch.object(reassessment, "HISTORY_OUTPUT", history),
                patch.object(reassessment, "_settlement_index", return_value={}),
            ):
                first = self._history_observation(odds=1.90)
                reassessment._append_history([first], self.now)
                later_now = self.now + timedelta(minutes=15)
                moved = self._history_observation(
                    odds=1.93,
                    quote_time=(self.now + timedelta(minutes=14)).isoformat(),
                )
                result = reassessment._append_history([moved], later_now)
                payload = json.loads(history.read_text(encoding="utf-8"))

        self.assertEqual(result["new_snapshots_added"], 1)
        self.assertEqual(len(payload["records"]), 2)
        self.assertEqual({row["bookmaker_odds"] for row in payload["records"]}, {1.90, 1.93})

    def test_scope_retention_caps_revisions_and_preserves_settled_anchor(self):
        rows = []
        for index in range(16):
            row = self._history_observation(
                odds=1.80 + index * 0.03,
                quote_time=(self.now + timedelta(minutes=index)).isoformat(),
            )
            row.update({
                "settlement_status": "SETTLED",
                "settlement_result": "over",
                "settled_at": (self.now + timedelta(hours=2)).isoformat(),
                "settlement_source": "test official result",
            })
            rows.append(row)

        compacted, stats = reassessment._compact_history_records(rows)

        self.assertLessEqual(len(compacted), reassessment.MAX_SNAPSHOTS_PER_SCOPE)
        self.assertEqual(stats["settled_anchors_preserved"], 1)
        self.assertTrue(any(
            row.get("settlement_status") == "SETTLED"
            and row.get("settlement_result") == "over"
            and row.get("quote_timestamp") == rows[-1]["quote_timestamp"]
            for row in compacted
        ))

    def test_fixture_cap_bounds_all_lines_while_preserving_each_settled_scope(self):
        rows = []
        for line_index in range(10):
            line = 1.5 + (line_index * 0.5)
            for observation in range(10):
                row = self._history_observation(
                    odds=1.80 + observation * 0.02,
                    quote_time=(self.now + timedelta(minutes=observation)).isoformat(),
                    event_id="one-fixture-many-lines",
                )
                row["line"] = line
                row["sportybet_specifier"] = f"total={line:g}"
                row["snapshot_id"] = reassessment._fingerprint(row)
                row.update({
                    "settlement_status": "SETTLED",
                    "settlement_result": "over",
                    "settled_at": self.now.isoformat(),
                    "settlement_source": "test official result",
                })
                rows.append(row)

        compacted, stats = reassessment._compact_history_records(rows)

        self.assertEqual(len(compacted), reassessment.MAX_SNAPSHOTS_PER_FIXTURE)
        self.assertEqual(stats["per_fixture_snapshots_trimmed"], 16)
        self.assertEqual(stats["settled_anchors_preserved"], 10)
        settled_scopes = {reassessment._snapshot_scope_key(row) for row in compacted if row.get("settlement_status") == "SETTLED"}
        self.assertEqual(len(settled_scopes), 10)

    def test_global_soft_cap_never_discards_settled_scope_anchors(self):
        rows = []
        for index in range(6):
            row = self._history_observation(event_id=f"evt-settled-{index}")
            row.update({
                "settlement_status": "SETTLED",
                "settlement_result": "over",
                "settled_at": self.now.isoformat(),
                "settlement_source": "test official result",
            })
            rows.append(row)

        compacted, stats = reassessment._compact_history_records(rows, max_total=3)

        self.assertEqual(len(compacted), 6, "the global cap must yield to settled outcome anchors")
        self.assertEqual(stats["settled_anchors_preserved"], 6)
        self.assertTrue(stats["record_cap_soft_exceeded"])
        self.assertEqual({row["event_id"] for row in compacted}, {f"evt-settled-{i}" for i in range(6)})

    def test_market_coverage_keeps_four_release_scopes_independent(self):
        future = (self.now + timedelta(hours=2)).isoformat()
        quote_stamp = (self.now - timedelta(seconds=30)).isoformat()
        source_rows = [
            {
                "sport": "football", "event_id": "football-1", "start_time": future,
                "expected_goals": {"total": 2.7},
                "market_odds_timestamp": quote_stamp,
                "sportybet_market": {"available": True, "fetched_at": quote_stamp, "markets": [
                    {"id": "18", "desc": "Over/Under", "specifier": "total=2.5", "outcomes": [
                        {"id": "football-over", "name": "Over 2.5", "odds": 1.90},
                        {"id": "football-under", "name": "Under 2.5", "odds": 1.90},
                    ]},
                ]},
            },
            {
                "sport": "tennis", "event_id": "tennis-1", "start_time": future,
                "calibrated_probabilities": {"p1": 0.56, "p2": 0.44},
                "analytics": {"total_games": {"line": 24.5, "calibrated_over": 0.54, "calibrated_under": 0.46}},
                "market_odds_timestamp": quote_stamp,
                "sportybet_market": {"available": True, "fetched_at": quote_stamp, "markets": [
                    {"id": "186", "desc": "Match Winner", "outcomes": [
                        {"id": "tennis-p1", "name": "Player One", "odds": 1.80},
                        {"id": "tennis-p2", "name": "Player Two", "odds": 2.00},
                    ]},
                ]},
            },
        ]
        nba_rows = [{
            "sport": "basketball", "event_id": "nba-1", "start_time": future,
            "expected_total": 224.2,
            "markets": {"total_ou": {
                "market_id": "225", "source": "SportyBet NG",
                "quote_timestamp": quote_stamp, "line": 224.5,
                "over_odds": 1.90, "under_odds": 1.90,
            }},
        }]
        records = [
            {"sport": "football", "event_id": "football-1", "market": "total_goals",
             "model_probability": 0.62, "fresh_exact_quote": True,
             "sportybet_market_id": "18", "passed_builder_gates": True},
            {"sport": "tennis", "event_id": "tennis-1", "market": "winner",
             "model_probability": 0.56, "fresh_exact_quote": True,
             "sportybet_market_id": "186", "passed_builder_gates": True},
            {"sport": "tennis", "event_id": "tennis-1", "market": "total_games",
             "model_probability": 0.54, "fresh_exact_quote": False,
             "sportybet_market_id": None},
            {"sport": "basketball", "event_id": "nba-1", "market": "total_ou",
             "model_probability": 0.58, "fresh_exact_quote": True,
             "sportybet_market_id": "225"},
        ]
        history = [{
            "sport": "football", "event_id": "football-settled",
            "market": "total_goals", "sportybet_market_id": "18",
            "settlement_status": "SETTLED", "settlement_result": "over",
        }]

        result = reassessment._market_coverage_summary(source_rows, nba_rows, records, history, self.now)
        gates = result["market_release_gates"]

        self.assertEqual(set(result["sports"]), {"football", "tennis", "basketball"})
        self.assertEqual(gates["football_totals"]["quote_backed_fixtures"], 1)
        self.assertEqual(gates["tennis_match_winner"]["quote_backed_fixtures"], 1)
        self.assertEqual(gates["tennis_total_games"]["quote_backed_fixtures"], 0)
        self.assertEqual(gates["tennis_total_games"]["model_backed_fixtures"], 1)
        self.assertEqual(gates["nba_market_225"]["quote_backed_fixtures"], 1)
        self.assertEqual(gates["football_totals"]["settled_fixtures"], 1)
        self.assertFalse(any(gate["promotion_allowed"] for gate in gates.values()))
        self.assertFalse(any(gate["qualified"] for gate in gates.values()))

    def test_no_active_fixtures_is_reported_as_no_active_not_market_failure(self):
        coverage = reassessment._market_coverage_summary([], [], [], [], self.now)
        for sport in ("football", "tennis", "basketball"):
            self.assertEqual(coverage["sports"][sport]["status"], "NO_ACTIVE_FIXTURES")
        for gate in coverage["market_release_gates"].values():
            self.assertEqual(gate["status"], "NO_ACTIVE_FIXTURES")
            self.assertEqual(gate["qualification_status"], "NOT_APPLICABLE_NO_ACTIVE_FIXTURES")

    def test_fingerprint_changes_when_price_or_model_probability_changes(self):
        base = {
            "sport": "football", "event_id": "evt", "market": "total_goals", "line": 2.5,
            "pick": "over", "quote_timestamp": "2026-11-06T12:00:00+00:00",
            "bookmaker_odds": 1.9, "model_probability": 0.63, "model_source": "test",
            "sportybet_market_id": "18", "sportybet_outcome_id": "over-id",
        }
        changed_price = {**base, "bookmaker_odds": 2.0}
        changed_probability = {**base, "model_probability": 0.65}
        self.assertNotEqual(reassessment._fingerprint(base), reassessment._fingerprint(changed_price))
        self.assertNotEqual(reassessment._fingerprint(base), reassessment._fingerprint(changed_probability))
        self.assertEqual(reassessment._fingerprint(base), reassessment._fingerprint(dict(base)))

    def test_settlement_join_scores_double_chance_as_yes_or_no(self):
        base = {"sport": "football", "event_id": "evt", "market": "double_chance", "line": None, "pick": "1x"}
        by_event = {("football", "evt"): {"actual": "p1", "settled": True}}
        self.assertEqual(reassessment._settle_result(base, by_event)["settlement_result"], "yes")
        by_event = {("football", "evt"): {"actual": "p2", "settled": True}}
        self.assertEqual(reassessment._settle_result(base, by_event)["settlement_result"], "no")


    def test_private_evidence_validator_accepts_unpriced_tennis_set_winner_research(self):
        row = {
            "sport": "tennis",
            "event_id": "tennis-set-private-validator",
            "start_time": "2026-11-10T12:00:00+00:00",
            "market": "set_winner",
            "set_number": 1,
            "pick": "p1",
            "model_probability": 0.5772,
            "prediction_role": "ALTERNATIVE",
            "alternative_source": "SYSTEM_RECOMMENDED",
            "candidate_status": "RESEARCH_ONLY_NO_LIVE_QUOTE",
            "research_only": True,
            "bookable": False,
            "qualification_allowed": False,
            "passed_builder_gates": False,
            "fresh_exact_quote": False,
        }
        candidates, generated_at = evidence_sync._validate_current_research_artifact({
            "current_research_candidates_generated_at": "2026-11-10T04:00:00+00:00",
            "current_research_candidates": [row],
        })
        self.assertEqual(generated_at, "2026-11-10T04:00:00+00:00")
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]["market"], "set_winner")
        self.assertEqual(candidates[0]["set_number"], 1)
        self.assertFalse(candidates[0]["bookable"])
        self.assertNotIn("sportybet_market_id", candidates[0])

    def test_private_evidence_validator_rejects_invalid_or_priced_set_winner_research(self):
        base = {
            "sport": "tennis",
            "event_id": "tennis-set-private-validator",
            "start_time": "2026-11-10T12:00:00+00:00",
            "market": "set_winner",
            "set_number": 2,
            "pick": "p2",
            "model_probability": 0.5772,
            "prediction_role": "ALTERNATIVE",
            "alternative_source": "SYSTEM_RECOMMENDED",
            "candidate_status": "RESEARCH_ONLY_NO_LIVE_QUOTE",
            "research_only": True,
            "bookable": False,
            "qualification_allowed": False,
            "passed_builder_gates": False,
            "fresh_exact_quote": False,
        }
        for bad_row in (
            {**base, "set_number": 3},
            {**base, "pick": "draw"},
            {**base, "sport": "football"},
            {**base, "sportybet_market_id": "202"},
        ):
            with self.subTest(bad_row=bad_row):
                with self.assertRaisesRegex(RuntimeError, "Unsafe or malformed"):
                    evidence_sync._validate_current_research_artifact({
                        "current_research_candidates_generated_at": "2026-11-10T04:00:00+00:00",
                        "current_research_candidates": [bad_row],
                    })


class PrivateEvidenceKVEncodingTests(unittest.TestCase):
    @staticmethod
    def document(payload: str) -> dict:
        return {
            "record_type": "cross_sport_market_reassessment",
            "generated_at": "2026-11-15T07:00:00+00:00",
            "mode": "PAPER_ONLY",
            "record_count": 1,
            "records": [{"event_id": "private-test-event", "payload": payload}],
        }

    def test_small_legacy_json_stays_json_and_decodes(self):
        document = self.document("small")
        with patch.object(evidence_sync, "MAX_BYTES", 4096):
            encoded, content_type = evidence_sync._encode_kv_document(document)
            self.assertEqual(content_type, "application/json")
            self.assertEqual(evidence_sync._decode_kv_document(encoded), document)

    def test_oversized_history_is_gzipped_and_round_trips(self):
        document = self.document("repeatable-history-row:" * 1500)
        with patch.object(evidence_sync, "MAX_BYTES", 1024), patch.object(
            evidence_sync, "MAX_DOCUMENT_BYTES", 50000
        ):
            encoded, content_type = evidence_sync._encode_kv_document(document)
            self.assertEqual(content_type, "application/gzip")
            self.assertLess(len(encoded), 1024)
            self.assertTrue(encoded.startswith(bytes((0x1F, 0x8B))))
            self.assertEqual(evidence_sync._decode_kv_document(encoded), document)

    def test_uncompressible_history_still_over_limit_fails_closed(self):
        rng = random.Random(4315)
        noise = "".join(rng.choices(string.ascii_letters + string.digits, k=6000))
        document = self.document(noise)
        with patch.object(evidence_sync, "MAX_BYTES", 512), patch.object(
            evidence_sync, "MAX_DOCUMENT_BYTES", 10000
        ):
            with self.assertRaisesRegex(RuntimeError, "even after gzip"):
                evidence_sync._encode_kv_document(document)

    def test_gzip_expansion_is_bounded(self):
        document = self.document("large-but-compressible:" * 1000)
        with patch.object(evidence_sync, "MAX_BYTES", 1024), patch.object(
            evidence_sync, "MAX_DOCUMENT_BYTES", 40000
        ):
            encoded, content_type = evidence_sync._encode_kv_document(document)
        self.assertEqual(content_type, "application/gzip")
        with patch.object(evidence_sync, "MAX_BYTES", 1024), patch.object(
            evidence_sync, "MAX_DOCUMENT_BYTES", 100
        ):
            with self.assertRaisesRegex(RuntimeError, "decoded-document cap"):
                evidence_sync._decode_kv_document(encoded)

    def test_corrupt_gzip_is_rejected(self):
        with patch.object(evidence_sync, "MAX_BYTES", 1024), patch.object(
            evidence_sync, "MAX_DOCUMENT_BYTES", 4096
        ):
            with self.assertRaisesRegex(RuntimeError, "gzip value is corrupt"):
                evidence_sync._decode_kv_document(bytes((0x1F, 0x8B)) + b"not-a-valid-gzip")


if __name__ == "__main__":
    unittest.main(verbosity=2)
