#!/usr/bin/env python3
"""Offline contract tests for NCAA basketball data collection and quote capture."""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import record_college_basketball_research as collector


def scoreboard_event(event_id="1", state="in", completed=False, home_score="72", away_score="68"):
    return {
        "id": event_id,
        "date": "2026-12-22T20:00:00Z",
        "status": {
            "period": 2,
            "displayClock": "02:10",
            "type": {
                "state": state,
                "completed": completed,
                "shortDetail": "2nd Half" if state == "in" else "Final",
            },
        },
        "competitions": [{
            "competitors": [
                {"homeAway": "home", "score": home_score, "winner": home_score > away_score,
                 "team": {"id": "h", "displayName": "Home University"}},
                {"homeAway": "away", "score": away_score, "winner": away_score > home_score,
                 "team": {"id": "a", "displayName": "Away College"}},
            ],
        }],
    }


class CollegeBasketballCollectorTests(unittest.TestCase):
    def test_competitions_use_separate_espn_sources(self):
        self.assertIn("mens-college-basketball", collector.COMPETITIONS["NCAAM"]["base"])
        self.assertIn("womens-college-basketball", collector.COMPETITIONS["NCAAW"]["base"])

    def test_normalizes_live_state_score_period_and_clock(self):
        now = datetime(2026, 12, 22, 20, 0, tzinfo=timezone.utc)
        row = collector.normalize_event(scoreboard_event(), "NCAAM", now)
        self.assertEqual(row["game_state"], "live")
        self.assertEqual(row["home"]["score"], 72.0)
        self.assertEqual(row["away"]["score"], 68.0)
        self.assertEqual(row["period"], 2)
        self.assertEqual(row["clock"], "02:10")
        self.assertEqual(row["competition"], "NCAAM")

    def test_normalizes_final_result_and_result_is_not_inferred_from_odds(self):
        event = scoreboard_event(state="post", completed=True, home_score="72", away_score="68")
        row = collector.normalize_event(event, "NCAAM", datetime.now(timezone.utc))
        self.assertEqual(row["game_state"], "final")
        result = collector.final_result(row, row["observed_at"])
        self.assertEqual(result["home_score"], 72.0)
        self.assertEqual(result["away_score"], 68.0)
        self.assertEqual(result["winner"], "Home University")
        self.assertEqual(result["source"], "ESPN public scoreboard")

    def test_appends_period_and_score_changes_and_keeps_five_minute_samples(self):
        now = datetime.now(timezone.utc)
        previous = collector.normalize_event(scoreboard_event(), "NCAAM", now - timedelta(minutes=5))
        current = collector.normalize_event(scoreboard_event(), "NCAAM", now)
        self.assertTrue(collector.should_append(previous, current))
        changed = collector.normalize_event(scoreboard_event(home_score="74"), "NCAAM", now)
        self.assertTrue(collector.should_append(previous, changed))

    def test_deduplicates_unchanged_final_result(self):
        now = datetime.now(timezone.utc)
        final_event = scoreboard_event(state="post", completed=True)
        first = collector.normalize_event(final_event, "NCAAM", now - timedelta(minutes=5))
        second = collector.normalize_event(final_event, "NCAAM", now)
        self.assertFalse(collector.should_append(first, second))

    def test_market_outcomes_preserve_exact_ids_specifiers_and_odds(self):
        event = {
            "markets": [{
                "id": "225", "name": "Total Points", "specifier": "total=145.5", "status": "0",
                "outcomes": [
                    {"id": "12", "name": "Over 145.5", "odds": 1.91, "active": True},
                    {"id": "13", "name": "Under 145.5", "odds": 1.89, "active": True},
                ],
            }],
        }
        markets = collector.normalize_market_event(event)
        self.assertEqual(markets[0]["market_id"], "225")
        self.assertEqual(markets[0]["specifier"], "total=145.5")
        self.assertEqual(markets[0]["outcomes"][0]["odds"], 1.91)
        self.assertEqual(markets[0]["outcomes"][1]["name"], "Under 145.5")

    def test_identifies_womens_and_mens_competitions_separately(self):
        self.assertEqual(collector.identify_competition({"tournament": "USA NCAA Women"}, {}), "NCAAW")
        self.assertEqual(collector.identify_competition({"tournament": "USA NCAA Men's Basketball"}, {}), "NCAAM")

    def test_refuses_ambiguous_unlabelled_market_events(self):
        self.assertIsNone(collector.identify_competition({"tournament": "International Basketball"}, {}))

    def test_team_name_matching_is_case_and_suffix_tolerant(self):
        self.assertGreaterEqual(collector.team_similarity("Duke Blue Devils", "Duke"), 0.62)
        self.assertGreaterEqual(collector.team_similarity("UConn Huskies", "Connecticut Huskies"), 0.62)

    def test_backfill_has_finite_target(self):
        dates = collector.backfill_dates(datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc))
        self.assertEqual(len(dates), 45)
        self.assertEqual(len(set(dates)), 45)


if __name__ == "__main__":
    unittest.main(verbosity=2)
