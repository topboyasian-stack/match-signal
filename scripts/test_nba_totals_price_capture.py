#!/usr/bin/env python3
"""Regression tests for fresh immutable NBA market-225 price capture."""
import copy
import hashlib
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from expansion_pipeline import NBA_TOTALS_MODEL_VERSION
from live_expansion_pipeline import append_nba_totals_publication_snapshots, sportybet_basketball_feed
from capture_nba_totals_prices import attach_fresh_quote, capture, capture_timestamp, diagnose_fixture_quote, file_sha256, nearby_feed_events, sportybet_basketball_feed_paged


def make_prediction(now, **overrides):
    prediction = {
        "event_id": "espn-101",
        "start_time": (now + timedelta(hours=2)).isoformat(),
        "player_1": "Boston Celtics",
        "player_2": "New York Knicks",
        "totals_model_version": NBA_TOTALS_MODEL_VERSION,
        "expected_total": 224.5,
        "markets": {"moneyline": {"home": 0.55, "away": 0.45}},
    }
    prediction.update(overrides)
    return prediction


def make_quote(now, **overrides):
    quote = {
        "line": 220.5,
        "over_odds": 1.91,
        "under_odds": 1.89,
        "market_id": "225",
        "source": "SportyBet Nigeria",
        "sportybet_event_id": "sr:match:12345",
        "quote_timestamp": now.isoformat(),
        "quote_capture_basis": "SportyBet API response observed_at",
        "settlement": "Official final score including overtime",
    }
    quote.update(overrides)
    return quote


class PriceCaptureTests(unittest.TestCase):
    def test_capture_uses_explicit_post_publication_handoff_without_duplicate_workflow_run(self):
        root = Path(__file__).resolve().parents[1]
        workflow_path = root / ".github" / "workflows" / "nba-totals-price-capture.yml"
        workflow = workflow_path.read_text(encoding="utf-8")
        self.assertNotIn("\n  workflow_run:\n", workflow)
        self.assertNotIn("if: github.event_name != 'workflow_run'", workflow)
        push_paths = workflow.split("\n  push:\n", 1)[1].split("\npermissions:\n", 1)[0]
        self.assertIn("'scripts/capture_nba_totals_prices.py'", push_paths)
        self.assertNotIn("'scripts/live_expansion_pipeline.py'", push_paths)
        self.assertNotIn("'.github/workflows/nba-totals-price-capture.yml'", push_paths)
        self.assertIn("cron: '2,12,22,32,42,52 * * * *'", workflow)
        live_expansion = (root / ".github" / "workflows" / "live-expansion.yml").read_text(encoding="utf-8")
        self.assertIn("Revalidate prediction-source hash and dispatch exact SportyBet market-225 capture", live_expansion)
        self.assertIn("gh workflow run nba-totals-price-capture.yml --ref main", live_expansion)

    def test_basketball_page_scopes_sportybet_feed_to_nba(self):
        root = Path(__file__).resolve().parents[1]
        page_script = (root / "basketball-live.js").read_text(encoding="utf-8")
        page_html = (root / "basketball.html").read_text(encoding="utf-8")
        proxy_script = (root / "functions" / "api" / "sportybet-basketball.js").read_text(encoding="utf-8")
        booking_script = (root / "functions" / "api" / "sportybet-booking.js").read_text(encoding="utf-8")
        basketball_booking_script = (root / "functions" / "api" / "sportybet-basketball-booking.js").read_text(encoding="utf-8")
        espn_script = (root / "functions" / "api" / "espn.js").read_text(encoding="utf-8")
        runtime_sources = {
            "NBA SportyBet feed": proxy_script,
            "NBA ticket revalidation": basketball_booking_script,
            "shared SportyBet booking": booking_script,
            "ESPN proxy": espn_script,
        }
        for label, source in runtime_sources.items():
            for unsupported in ("cache:'no-store'", "cache: 'no-store'", 'cache: "no-store"'):
                self.assertNotIn(unsupported, source, f"{label} must not pass unsupported RequestInit.cache in Cloudflare Workers")
        wrangler = (root / "wrangler.toml").read_text(encoding="utf-8")
        self.assertIn('compatibility_flags = ["nodejs_compat"]', wrangler)
        self.assertIn('compatibility_date = "2026-11-10"', wrangler)

        self.assertIn("tournamentId=sr%3Atournament%3A132", page_script)
        self.assertIn("basketball-live.js?v=20261104-nba-probability-cohort1", page_html)
        self.assertIn("u.searchParams.get('tournamentId')||NBA_TOURNAMENT_ID", proxy_script)
        self.assertIn("if(!allTournaments&&tournamentId!==NBA_TOURNAMENT_ID)", proxy_script)
        self.assertIn("const allTournaments=String(u.searchParams.get('all')||'').toLowerCase()==='true'", proxy_script)
        self.assertNotIn("if(tournamentId)params.tournamentId=tournamentId;", proxy_script)
        self.assertIn("const eventTournamentId=String(t?.id||t?.tournamentId||t?.tournament_id||e?.tournamentId||e?.tournament_id||nestedTournament?.id||nestedTournament?.tournamentId||'')", proxy_script)
        self.assertIn("function readEventId(e)", proxy_script)
        self.assertIn("function readEventStart(e)", proxy_script)
        self.assertIn("function readTeamName(...values)", proxy_script)
        self.assertIn("X-Match-Signal-Cache", proxy_script)
        self.assertIn("STALE_FALLBACK", proxy_script)
        self.assertIn("if(!allTournaments&&eventTournamentId!==NBA_TOURNAMENT_ID)continue;", proxy_script)
        self.assertIn("PAGINATION_END_EMPTY_DATA", proxy_script)
        self.assertIn("source_diagnostics", proxy_script)
        self.assertIn("upstream_total_events", proxy_script)
        self.assertIn("data_keys", proxy_script)
        self.assertIn("TOURNAMENTS_ARRAY_EMPTY", proxy_script)
        # The public feed accepts both grouped PC events and flat WAP event arrays.
        self.assertIn("const hasValidEventList=attempts.some", proxy_script)
        self.assertIn("Array.isArray(a.payload?.data)", proxy_script)
        self.assertIn("catalogue_page_has_more", proxy_script)
        self.assertIn("Number(attempt.event_count)>=pageSize", proxy_script)

        # Any slip containing NBA totals must fail closed instead of returning
        # a share code when either our validation or SportyBet accepts only
        # part of the requested set of legs.
        self.assertIn("const hasBasketballLeg = legs.some", booking_script)
        self.assertIn("if (hasBasketballLeg && preExcluded.length > 0)", booking_script)
        self.assertIn("BASKETBALL_SLIP_REJECTED_PARTIAL", booking_script)
        self.assertIn("booking_code_withheld: true", booking_script)
        self.assertLess(
            booking_script.index("if (hasBasketballLeg && preExcluded.length > 0)"),
            booking_script.index("const sharePayload = JSON.stringify"),
        )
        self.assertLess(
            booking_script.index("unavailable.length > 0 ||"),
            booking_script.index("const deadline = Number(data?.deadline || 0);"),
        )


    def setUp(self):
        self.now = datetime.now(timezone.utc)

    def test_feed_paginates_seven_day_window_and_merges_duplicate_market_rows(self):
        first_page = [
            {"event_id": f"event-{i}", "home": f"Home {i}", "away": f"Away {i}",
             "fetched_at": self.now.isoformat(), "markets": []}
            for i in range(100)
        ]
        second_page = [
            {"event_id": "event-100", "home": "Home 100", "away": "Away 100",
             "fetched_at": self.now.isoformat(), "markets": [
                 {"id": "225", "specifier": "total=220.5", "outcomes": []}
             ]},
            {"event_id": "event-0", "home": "Home 0", "away": "Away 0",
             "fetched_at": (self.now + timedelta(seconds=1)).isoformat(), "markets": [
                 {"id": "225", "specifier": "total=221.5", "outcomes": []}
             ]},
        ]

        class Response:
            def __init__(self, events):
                self.events = events
            def raise_for_status(self):
                return None
            def json(self):
                return {"ok": True, "events": self.events}

        with patch("capture_nba_totals_prices.S.get", side_effect=[
            Response(first_page), Response(second_page), Response([])
        ]) as feed_get:
            events, error, diagnostics = sportybet_basketball_feed_paged(max_pages=5)

        self.assertIsNone(error)
        self.assertEqual([call.kwargs["params"]["pageNum"] for call in feed_get.call_args_list], [1, 2, 3])
        self.assertTrue(all(call.kwargs["params"]["timeline"] == 168 for call in feed_get.call_args_list))
        self.assertTrue(all(call.kwargs["params"]["tournamentId"] == "sr:tournament:132" for call in feed_get.call_args_list))
        self.assertEqual(len(events), 101)
        duplicate = next(row for row in events if row["event_id"] == "event-0")
        self.assertEqual({market["specifier"] for market in duplicate["markets"]}, {"total=221.5"})

    def test_live_expansion_paginates_after_filtered_short_nba_page(self):
        # The proxy filters a multi-sport catalogue to NBA events before returning
        # the page, so a short NBA list does not mean the raw catalogue is exhausted.
        first_page = [
            {"event_id": "nba-1", "home": "Boston Celtics", "away": "New York Knicks",
             "start_time": self.now.isoformat(), "fetched_at": self.now.isoformat(), "markets": []},
            {"event_id": "nba-2", "home": "Chicago Bulls", "away": "Miami Heat",
             "start_time": self.now.isoformat(), "fetched_at": self.now.isoformat(), "markets": []},
        ]
        second_page = [
            {"event_id": "nba-3", "home": "Los Angeles Lakers", "away": "Phoenix Suns",
             "start_time": self.now.isoformat(), "fetched_at": self.now.isoformat(), "markets": []},
        ]

        class Response:
            def __init__(self, payload):
                self.payload = payload
            def raise_for_status(self):
                return None
            def json(self):
                return self.payload

        with patch("live_expansion_pipeline.S.get", side_effect=[
            Response({"ok": True, "events": first_page, "catalogue_page_has_more": True}),
            Response({"ok": True, "events": second_page, "catalogue_page_has_more": False}),
        ]) as feed_get:
            events, error = sportybet_basketball_feed(max_pages=5)

        self.assertIsNone(error)
        self.assertEqual([call.kwargs["params"]["pageNum"] for call in feed_get.call_args_list], [1, 2])
        self.assertEqual({row["event_id"] for row in events}, {"nba-1", "nba-2", "nba-3"})

    def test_feed_continues_after_a_short_nonfinal_page(self):
        first_page = [
            {"event_id": f"short-{i}", "home": f"Home {i}", "away": f"Away {i}",
             "fetched_at": self.now.isoformat(), "markets": []}
            for i in range(3)
        ]
        second_page = [
            {"event_id": f"later-{i}", "home": f"Later Home {i}", "away": f"Later Away {i}",
             "fetched_at": self.now.isoformat(), "markets": []}
            for i in range(2)
        ]

        class Response:
            def __init__(self, events):
                self.events = events
            def raise_for_status(self):
                return None
            def json(self):
                return {"ok": True, "events": self.events}

        with patch("capture_nba_totals_prices.S.get", side_effect=[
            Response(first_page), Response(second_page), Response([])
        ]) as feed_get:
            events, error, diagnostics = sportybet_basketball_feed_paged(max_pages=5)

        self.assertIsNone(error)
        self.assertEqual([call.kwargs["params"]["pageNum"] for call in feed_get.call_args_list], [1, 2, 3])
        self.assertEqual({row["event_id"] for row in events}, {"short-0", "short-1", "short-2", "later-0", "later-1"})

    def test_feed_continues_when_filtered_page_is_empty_but_catalogue_has_more(self):
        first_page = [
            {"event_id": "nba-first", "home": "Home A", "away": "Away A",
             "fetched_at": self.now.isoformat(), "markets": []}
        ]
        third_page = [
            {"event_id": "nba-third", "home": "Home C", "away": "Away C",
             "fetched_at": self.now.isoformat(), "markets": []}
        ]

        class Response:
            def __init__(self, events, has_more):
                self.events = events
                self.has_more = has_more
            def raise_for_status(self):
                return None
            def json(self):
                return {
                    "ok": True,
                    "events": self.events,
                    "catalogue_page_has_more": self.has_more,
                }

        # Page 2 contains no NBA events after the server-side filter, but the
        # raw SportyBet catalogue still has page 3. The collector must not stop.
        with patch("capture_nba_totals_prices.S.get", side_effect=[
            Response(first_page, True), Response([], True), Response(third_page, False)
        ]) as feed_get:
            events, error, diagnostics = sportybet_basketball_feed_paged(max_pages=5)

        self.assertIsNone(error)
        self.assertEqual(
            [call.kwargs["params"]["pageNum"] for call in feed_get.call_args_list],
            [1, 2, 3],
        )
        self.assertEqual({row["event_id"] for row in events}, {"nba-first", "nba-third"})

    def test_feed_retries_transient_503_before_stopping_pagination(self):
        event = {
            "event_id": "retry-event", "home": "Boston Celtics", "away": "New York Knicks",
            "fetched_at": self.now.isoformat(), "markets": [],
        }

        class Response:
            def __init__(self, status_code, payload):
                self.status_code = status_code
                self.payload = payload
            def raise_for_status(self):
                if self.status_code >= 400:
                    raise RuntimeError("HTTP " + str(self.status_code))
            def json(self):
                return self.payload

        with patch("capture_nba_totals_prices.S.get", side_effect=[
            Response(503, {"ok": False, "error": "temporary upstream failure"}),
            Response(200, {
                "ok": True, "events": [event], "catalogue_page_has_more": False,
                "source_diagnostics": [],
            }),
        ]) as feed_get, patch("live_expansion_pipeline.time.sleep") as sleep:
            events, error, diagnostics = sportybet_basketball_feed_paged(max_pages=3)

        self.assertIsNone(error)
        self.assertEqual(feed_get.call_count, 2)
        self.assertEqual([row["event_id"] for row in events], ["retry-event"])
        self.assertIn({
            "collector_page_num": 1,
            "retry_count": 1,
            "retry_reason": "transient_http_or_transport",
        }, diagnostics)
        sleep.assert_called_once()

    def test_feed_returns_partial_pages_and_retains_upstream_diagnostics(self):
        class Response:
            def __init__(self, events, ok=True, error=None, source_diagnostics=None):
                self.events = events
                self.ok = ok
                self.error = error
                self.source_diagnostics = source_diagnostics or []
            def raise_for_status(self):
                return None
            def json(self):
                return {
                    "ok": self.ok, "events": self.events, "error": self.error,
                    "source_diagnostics": self.source_diagnostics,
                }

        first_page = [
            {"event_id": f"event-{i}", "markets": []} for i in range(3)
        ]
        with patch("capture_nba_totals_prices.S.get", side_effect=[
            Response(first_page, source_diagnostics=[{
                "page_num": 1, "upstream_total_events": 37, "event_count": 3,
                "response_shape": "TOURNAMENTS_PRESENT",
            }]),
            Response([], ok=False, error="page two has no tournament data", source_diagnostics=[{
                "page_num": 2, "upstream_total_events": None, "event_count": 0,
                "response_shape": "TOURNAMENTS_MISSING",
            }]),
        ]):
            events, error, diagnostics = sportybet_basketball_feed_paged(max_pages=3)

        self.assertEqual(len(events), 3)
        self.assertIn("page 2", error)
        self.assertEqual([row["upstream_total_events"] for row in diagnostics], [37, None])
        self.assertEqual([row["collector_page_num"] for row in diagnostics], [1, 2])

    def test_captures_exact_fresh_pair_and_calculates_direction(self):
        prediction = make_prediction(self.now)
        changed = attach_fresh_quote(prediction, make_quote(self.now), self.now)
        self.assertTrue(changed)
        market = prediction["markets"]["total_ou"]
        self.assertEqual(market["market_id"], "225")
        self.assertEqual(market["line"], 220.5)
        self.assertEqual(market["over_odds"], 1.91)
        self.assertEqual(market["under_odds"], 1.89)
        self.assertEqual(market["pick"], "over")
        self.assertEqual(market["projection_edge_points"], 4.0)
        self.assertTrue(prediction["signal_quality"]["total_market_available"])
        self.assertEqual(prediction["markets"]["moneyline"]["home"], 0.55)

    def test_new_quote_timestamp_gets_its_own_immutable_snapshot_not_a_new_bet(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "snapshots.json"
            prediction = make_prediction(self.now)
            prediction["generated_at"] = self.now.isoformat()
            self.assertTrue(attach_fresh_quote(prediction, make_quote(self.now), self.now))

            first_published = self.now + timedelta(seconds=3)
            first = append_nba_totals_publication_snapshots(
                [prediction], path, published_at=first_published.isoformat()
            )
            self.assertEqual(first["added"], 1)

            revised = copy.deepcopy(prediction)
            second_quote = self.now + timedelta(minutes=1)
            revised["markets"]["total_ou"]["quote_timestamp"] = second_quote.isoformat()
            second_published = second_quote + timedelta(seconds=3)
            second = append_nba_totals_publication_snapshots(
                [revised], path, published_at=second_published.isoformat()
            )
            self.assertEqual(second["added"], 1)

            duplicate = append_nba_totals_publication_snapshots(
                [revised], path, published_at=(second_quote + timedelta(seconds=6)).isoformat()
            )
            self.assertEqual(duplicate["added"], 0)

            snapshots = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(len(snapshots), 2)
            self.assertEqual(len({row["publication_snapshot_id"] for row in snapshots}), 2)
            self.assertEqual({row["event_id"] for row in snapshots}, {"espn-101"})
            self.assertEqual(
                {row["markets"]["total_ou"]["quote_timestamp"] for row in snapshots},
                {self.now.isoformat(), second_quote.isoformat()},
            )

    def test_freezes_both_prices_even_when_there_is_no_directional_lean(self):
        prediction = make_prediction(self.now, expected_total=221.0)
        self.assertTrue(attach_fresh_quote(prediction, make_quote(self.now), self.now))
        market = prediction["markets"]["total_ou"]
        self.assertIsNone(market["pick"])
        self.assertEqual(market["lean"], "NO_CLEAR_LEAN")
        self.assertEqual(market["over_odds"], 1.91)
        self.assertEqual(market["under_odds"], 1.89)

    def test_rejects_stale_future_started_wrong_source_and_incomplete_pairs(self):
        prediction = make_prediction(self.now)
        self.assertFalse(attach_fresh_quote(prediction, make_quote(self.now-timedelta(minutes=16)), self.now))
        self.assertFalse(attach_fresh_quote(prediction, make_quote(self.now+timedelta(minutes=3)), self.now))
        self.assertFalse(attach_fresh_quote(prediction, make_quote(self.now, source="Other bookmaker"), self.now))
        self.assertFalse(attach_fresh_quote(prediction, make_quote(self.now, under_odds=None), self.now))
        started = make_prediction(self.now, start_time=(self.now-timedelta(minutes=1)).isoformat())
        self.assertFalse(attach_fresh_quote(started, make_quote(self.now), self.now))

    def test_skips_old_model_predictions_and_counts_only_fresh_exact_matches(self):
        prediction = make_prediction(self.now)
        legacy = make_prediction(self.now, event_id="old", totals_model_version="nba-total-v3")
        quote = make_quote(self.now)
        with patch("capture_nba_totals_prices.sportybet_total_for_fixture", return_value=quote):
            candidates, stats = capture([prediction, legacy], [], self.now)
        self.assertEqual(stats["upcoming_v5_predictions"], 1)
        self.assertEqual(stats["exact_fresh_market_matches"], 1)
        self.assertEqual(stats["prediction_price_updates"], 1)
        self.assertEqual(len(candidates), 1)
        self.assertEqual(legacy["totals_model_version"], "nba-total-v3")

    def test_fixture_diagnostics_separate_unopened_market_from_matching_errors(self):
        fixture = {
            "home": "Boston Celtics", "away": "New York Knicks",
            "date": (self.now + timedelta(hours=2)).isoformat(),
        }
        no_event = [{
            "event_id": "other", "home": "Chicago Bulls", "away": "Miami Heat",
            "start_time": fixture["date"], "fetched_at": self.now.isoformat(), "markets": [],
        }]
        self.assertEqual(
            diagnose_fixture_quote(fixture, no_event, self.now),
            "SPORTYBET_FIXTURE_NOT_LISTED_IN_FEED",
        )

        partial_identity = [{
            "event_id": "partial", "home": "Boston Celtics", "away": "Miami Heat",
            "start_time": fixture["date"], "fetched_at": self.now.isoformat(), "markets": [],
        }]
        self.assertEqual(
            diagnose_fixture_quote(fixture, partial_identity, self.now),
            "SPORTYBET_PARTIAL_TEAM_IDENTITY_MATCH",
        )

        wrong_time = [{
            "event_id": "same", "home": "Boston Celtics", "away": "New York Knicks",
            "start_time": (self.now + timedelta(hours=3)).isoformat(),
            "fetched_at": self.now.isoformat(), "markets": [],
        }]
        self.assertEqual(
            diagnose_fixture_quote(fixture, wrong_time, self.now),
            "SPORTYBET_START_TIME_MISMATCH_OVER_45_MIN",
        )

        no_market = [{
            "event_id": "same", "home": "Boston Celtics", "away": "New York Knicks",
            "start_time": fixture["date"], "fetched_at": self.now.isoformat(), "markets": [],
        }]
        self.assertEqual(
            diagnose_fixture_quote(fixture, no_market, self.now),
            "MARKET_225_NOT_OFFERED_FOR_MATCHED_FIXTURE",
        )

        incomplete = [{
            "event_id": "same", "home": "Boston Celtics", "away": "New York Knicks",
            "start_time": fixture["date"], "fetched_at": self.now.isoformat(),
            "markets": [{"id": "225", "specifier": "total=220.5", "outcomes": []}],
        }]
        self.assertEqual(
            diagnose_fixture_quote(fixture, incomplete, self.now),
            "MARKET_225_LINE_OR_BOTH_PRICES_UNUSABLE",
        )

        valid = [{
            "event_id": "same", "home": "Boston Celtics", "away": "New York Knicks",
            "start_time": fixture["date"], "fetched_at": self.now.isoformat(),
            "markets": [{
                "id": "225", "specifier": "total=220.5", "outcomes": [
                    {"name": "Over", "odds": 1.91, "active": True},
                    {"name": "Under", "odds": 1.89, "active": True},
                ],
            }],
        }]
        self.assertEqual(diagnose_fixture_quote(fixture, valid, self.now), "MATCHED")
        nearby = nearby_feed_events(fixture, valid)
        self.assertEqual(len(nearby), 1)
        self.assertEqual(nearby[0]["home"], "Boston Celtics")
        self.assertTrue(nearby[0]["market_225_present"])
        self.assertLessEqual(nearby[0]["minutes_from_fixture"], 180)

    def test_file_sha256_matches_exact_persisted_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nba_predictions.json"
            payload = b'{"event_id":"fresh"}\\n'
            path.write_bytes(payload)
            self.assertEqual(file_sha256(path), hashlib.sha256(payload).hexdigest())

    def test_capture_time_is_taken_after_feed_response_not_before(self):
        before_response = self.now
        fetched = before_response + timedelta(seconds=3)
        feed = [{"fetched_at": fetched.isoformat()}]
        self.assertEqual(capture_timestamp(feed, before_response), fetched)

    def test_capture_time_does_not_follow_unbounded_future_feed_clock(self):
        before_response = self.now
        feed = [{"fetched_at": (before_response + timedelta(minutes=3)).isoformat()}]
        self.assertEqual(capture_timestamp(feed, before_response), before_response)

    def test_does_not_overwrite_a_newer_price_snapshot(self):
        newer = make_quote(self.now)
        prediction = make_prediction(self.now, markets={"total_ou": dict(newer)})
        older = make_quote(self.now-timedelta(minutes=2), line=218.5, over_odds=1.8, under_odds=2.1)
        self.assertFalse(attach_fresh_quote(prediction, older, self.now))
        self.assertEqual(prediction["markets"]["total_ou"]["line"], 220.5)
        self.assertEqual(prediction["markets"]["total_ou"]["over_odds"], 1.91)


if __name__ == "__main__":
    unittest.main(verbosity=2)
