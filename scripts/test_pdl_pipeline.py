"""Regression tests for safe PDL source-failure handling."""
import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location("pdl_pipeline", Path(__file__).with_name("pdl_pipeline.py"))
pdl = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(pdl)


class PDLSourceFailureTests(unittest.TestCase):
    def test_betstudy_upcoming_reads_full_schedule_not_only_three_computer_predictions(self):
        today=datetime.now(timezone.utc).date()
        later=today+timedelta(days=3)
        later2=today+timedelta(days=7)
        yesterday=today-timedelta(days=1)

        def heading(day):
            return day.strftime("%d.%m.%Y %A")

        html=f"""
        <h1>England U21 Professional Development League 2</h1>
        <div>{heading(today)}</div>
        <a>Wigan Athletic U21</a><span>13:00</span><a>Sheffield Wednesday U21</a>
        <a>Fleetwood Town U21</a><span>13:00</span><a>Sheffield United U21</a>
        <a>Queens Park Rangers U21</a><span>13:30</span><a>Swansea City U21</a>
        <div>{heading(later)}</div>
        <a>Bristol City U21</a><span>14:00</span><a>Cardiff City U21</a>
        <div>{heading(later2)}</div>
        <a>Bolton Wanderers U21</a><span>13:00</span><a>Wigan Athletic U21</a>
        <div>{heading(yesterday)}</div>
        <a>Old Home U21</a><span>3 - 1</span><a>Old Away U21</a>
        <h3>COMPUTER PREDICTION</h3>
        <h4>Wigan Athletic U21 - Sheffield Wednesday U21</h4>
        <div>{today.strftime("%d %B %Y")} 13:00</div>
        <h3>U21 Professional Development League 2 Predictions</h3>
        """

        class Response:
            text=html
            def raise_for_status(self):
                return None

        with patch.object(pdl.S,"get",return_value=Response()):
            rows=pdl.betstudy_upcoming()

        self.assertEqual(len(rows),5)
        self.assertEqual(
            {(row["home"],row["away"]) for row in rows},
            {
                ("Wigan Athletic U21","Sheffield Wednesday U21"),
                ("Fleetwood Town U21","Sheffield United U21"),
                ("Queens Park Rangers U21","Swansea City U21"),
                ("Bristol City U21","Cardiff City U21"),
                ("Bolton Wanderers U21","Wigan Athletic U21"),
            },
        )
        self.assertTrue(all(row["source"]=="BetStudy full PDL league fixture schedule" for row in rows))
        self.assertFalse(any("Old Home" in row["home"] for row in rows))

    def test_sportybet_upcoming_accepts_flat_event_array_for_the_exact_pdl2_competition(self):
        start=datetime.now(timezone.utc)+timedelta(days=2)
        payload={
            "bizCode":10000,
            "data":[{
                "eventId":"flat-pdl-event",
                "estimateStartTime":int(start.timestamp()*1000),
                "homeTeamName":"Wigan Athletic U21",
                "awayTeamName":"Sheffield Wednesday U21",
                "sport":{"category":{
                    "name":"England Amateur",
                    "tournament":{"name":"U21 Professional Development League 2","id":"pdl2"}
                }},
            }],
        }

        class Response:
            def raise_for_status(self):
                return None
            def json(self):
                return payload

        with patch.object(pdl.S,"get",return_value=Response()):
            rows=pdl.sportybet_upcoming()

        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["event_id"],"flat-pdl-event")
        self.assertEqual(rows[0]["home"],"Wigan Athletic U21")
        self.assertEqual(rows[0]["away"],"Sheffield Wednesday U21")

    def test_yallasport_upcoming_parses_full_fixture_agenda_and_rolls_year(self):
        html="""
        <h1>Professional Development League 2026/27 fixtures</h1>
        <a>Tue 15 Dec, 16:00 Huddersfield Town U21#7 · 12p WWWLL×Bolton Wanderers Res.#1 · 21p DLWLW Match Center</a>
        <a>Fri 18 Dec, 17:00 Bristol City U21#8 · 12p WLLLW×Cardiff City U21#5 · 13p WLLDD Match Center</a>
        <a>Tue 5 Jan, 16:00 Barnsley U21#14 · 8p WLLDL×Millwall U21#16 · 6p LWWLL Match Center</a>
        """

        class Response:
            text=html
            def raise_for_status(self):
                return None

        with patch.object(pdl.S,"get",return_value=Response()):
            rows=pdl.yallasport_upcoming()

        self.assertEqual(len(rows),3)
        by_pair={(row["home"],row["away"]):row for row in rows}
        self.assertIn(("Huddersfield Town U21","Bolton Wanderers U21"),by_pair)
        self.assertIn(("Bristol City U21","Cardiff City U21"),by_pair)
        january=by_pair[("Barnsley U21","Millwall U21")]
        self.assertTrue(january["start_time"].startswith("2027-01-05T13:00"))

    def test_yallasport_parser_handles_fixture_fields_split_across_nested_html_nodes(self):
        cards = [
            ("Tue 5 Jan, 16:00", "Barnsley U21", "#14 · 8p WWLLD×", "Millwall U21", "#16 · 6p WLWWL Match Center"),
            ("Fri 8 Jan, 16:00", "Huddersfield Town U21", "#7 · 12p WWWWW×", "Coventry City U21", "#4 · 14p WLLLD Match Center"),
            ("Fri 8 Jan, 16:00", "Bristol City U21", "#8 · 12p DWLLL×", "Colchester United U21", "#12 · 9p LLLWL Match Center"),
            ("Mon 11 Jan, 17:00", "Swansea City U21", "#3 · 18p WWWWW×", "Coventry City U21", "#4 · 14p WLLLD Match Center"),
            ("Tue 12 Jan, 16:00", "Wigan Athletic U21", "#11 · 10p LWWWL×", "Barnsley U21", "#14 · 8p WWLLD Match Center"),
            ("Tue 12 Jan, 16:00", "Bolton Wanderers Res.", "#1 · 21p WLDLW×", "Peterborough United U21", "#9 · 11p WLLWD Match Center"),
        ]
        html = "<h1>Professional Development League 2026/27 fixtures</h1>" + "".join(
            "<a><span>" + date_time + "</span><b>" + home + "</b><span>" + home_meta
            + "</span><b>" + away + "</b><span>" + away_meta + "</span></a>"
            for date_time, home, home_meta, away, away_meta in cards
        )

        class Response:
            text=html
            def raise_for_status(self):
                return None

        with patch.object(pdl.S,"get",return_value=Response()):
            rows=pdl.yallasport_upcoming()

        self.assertEqual(len(rows),6)
        self.assertEqual(len({pdl._fixture_key(row) for row in rows}),6)
        self.assertIn(("Bolton Wanderers U21","Peterborough United U21"),{(row["home"],row["away"]) for row in rows})

    def test_truescores_upcoming_parses_full_league_fixture_list(self):
        html="""
        <h1>English U21 Professional Development League 2</h1>
        <div>Round 12</div>
        <a>Live 73' ENG U21 League 2 Peterborough U21 1 3 Barnsley U21</a>
        <a>Live 72' ENG U21 League 2 Wigan Athletic U21 4 3 Sheffield Wed U21</a>
        <a>18/12 14:00 ENG U21 League 2 Bristol City U21 vs Cardiff City U21</a>
        <a>20/12 12:00 ENG U21 League 2 Barnsley U21 vs Fleetwood Town U21</a>
        <a>22/12 13:00 ENG U21 League 2 Bolton Wanderers U21 vs Wigan Athletic U21</a>
        <a>22/12 13:00 ENG U21 League 2 Sheffield Wed U21 vs Peterborough U21</a>
        <a>22/12 13:00 ENG U21 League 2 Hull City U21 vs Huddersfield Town U21</a>
        """

        class Response:
            text=html
            def raise_for_status(self):
                return None

        with patch.object(pdl.S,"get",return_value=Response()):
            rows=pdl.truescores_upcoming()

        self.assertEqual(len(rows),5)
        self.assertEqual(
            {(row["home"],row["away"]) for row in rows},
            {
                ("Bristol City U21","Cardiff City U21"),
                ("Barnsley U21","Fleetwood Town U21"),
                ("Bolton Wanderers U21","Wigan Athletic U21"),
                ("Sheffield Wednesday U21","Peterborough United U21"),
                ("Hull City U21","Huddersfield Town U21"),
            },
        )
        self.assertTrue(all(row["source"]=="TrueScores England U21 PDL2 fixture schedule" for row in rows))

    def test_uncorroborated_same_day_yalla_rows_are_not_promoted_as_future(self):
        now=datetime(2026,10,27,12,0,tzinfo=timezone.utc)
        rows=[
            {"event_id":"yalla-today","start_time":"2026-10-27T16:00:00+00:00","home":"Wigan Athletic U21","away":"Sheffield Wednesday U21"},
            {"event_id":"yalla-tomorrow","start_time":"2026-10-28T13:00:00+00:00","home":"Bristol City U21","away":"Cardiff City U21"},
        ]
        rows.extend([
            { "event_id":f"yalla-future-{i}", "start_time":f"2026-10-{28+i:02d}T13:00:00+00:00",
              "home":f"Future Home {i} U21", "away":f"Future Away {i} U21" }
            for i in range(4)
        ])
        with patch.object(pdl,"MIN_FULL_SCHEDULE_FUTURE_FIXTURES",1), \
             patch.object(pdl,"yallasport_upcoming",return_value=rows), \
             patch.object(pdl,"truescores_upcoming",side_effect=RuntimeError("not available")), \
             patch.object(pdl,"betstudy_upcoming",side_effect=RuntimeError("not available")), \
             patch.object(pdl,"sportybet_upcoming",side_effect=RuntimeError("not available")):
            fixtures,source=pdl.upcoming(now)

        self.assertEqual(source,"YallaSport")
        self.assertEqual(len(fixtures),5)
        self.assertNotIn("yalla-today",{row["event_id"] for row in fixtures})
        self.assertIn("yalla-tomorrow",{row["event_id"] for row in fixtures})

    def test_upcoming_unions_full_schedule_with_additional_sportybet_fixtures(self):
        now=datetime(2026,10,27,12,0,tzinfo=timezone.utc)
        schedule=[
            {"event_id":"schedule-a","start_time":"2026-10-28T13:00:00+00:00","home":"Wigan Athletic U21","away":"Sheffield Wednesday U21"},
            {"event_id":"schedule-b","start_time":"2026-10-29T13:00:00+00:00","home":"Bristol City U21","away":"Cardiff City U21"},
            {"event_id":"schedule-c","start_time":"2026-10-30T13:00:00+00:00","home":"Swansea City U21","away":"Queens Park Rangers U21"},
            {"event_id":"schedule-d","start_time":"2026-10-31T13:00:00+00:00","home":"Fleetwood Town U21","away":"Hull City U21"},
            {"event_id":"schedule-e","start_time":"2026-11-01T13:00:00+00:00","home":"Millwall U21","away":"Charlton Athletic U21"},
            {"event_id":"schedule-f","start_time":"2026-11-02T13:00:00+00:00","home":"Coventry City U21","away":"Peterborough United U21"},
        ]
        sporty=[
            {"event_id":"sporty-duplicate","start_time":"2026-10-28T14:00:00+00:00","home":"Wigan Athletic (R)","away":"Sheffield Wed U21"},
            {"event_id":"sporty-extra","start_time":"2026-11-03T13:00:00+00:00","home":"Bolton Wanderers U21","away":"Wigan Athletic U21"},
        ]
        with patch.object(pdl,"MIN_FULL_SCHEDULE_FUTURE_FIXTURES",6), \
             patch.object(pdl,"yallasport_upcoming",side_effect=RuntimeError("fixture source test")), \
             patch.object(pdl,"truescores_upcoming",return_value=schedule), \
             patch.object(pdl,"betstudy_upcoming",side_effect=RuntimeError("fixture source test")), \
             patch.object(pdl,"sportybet_upcoming",return_value=sporty):
            rows,source=pdl.upcoming(now)

        self.assertEqual(source,"TrueScores+SportyBet")
        self.assertEqual(len(rows),7)
        self.assertIn("schedule-a",{row["event_id"] for row in rows})
        self.assertNotIn("sporty-duplicate",{row["event_id"] for row in rows})
        self.assertIn("sporty-extra",{row["event_id"] for row in rows})

    def test_verified_schedule_snapshot_supplies_all_28_future_fixtures_when_live_sources_fail(self):
        now=datetime(2026,12,22,23,55,tzinfo=timezone.utc)
        three=[
            {"event_id":"betstudy-jan5","start_time":"2027-01-05T13:00:00+00:00","home":"Barnsley U21","away":"Millwall U21"},
            {"event_id":"betstudy-jan8a","start_time":"2027-01-08T13:00:00+00:00","home":"Bristol City U21","away":"Colchester United U21"},
            {"event_id":"betstudy-jan8b","start_time":"2027-01-08T13:00:00+00:00","home":"Huddersfield Town U21","away":"Coventry City U21"},
        ]
        with patch.object(pdl,"truescores_upcoming",side_effect=RuntimeError("HTML not parsed")), \
             patch.object(pdl,"betstudy_upcoming",return_value=three), \
             patch.object(pdl,"sportybet_upcoming",side_effect=RuntimeError("proxy unavailable")), \
             patch.object(pdl,"yallasport_upcoming",side_effect=RuntimeError("HTML not parsed")):
            rows,source=pdl.upcoming(now)
        self.assertEqual(len(rows),28)
        self.assertIn("VerifiedScheduleSnapshot",source)
        self.assertEqual(len({pdl._fixture_key(row) for row in rows}),28)
        self.assertTrue(any("Verified Yalla Sport fixture snapshot" in row.get("source","") for row in rows))

    def test_verified_schedule_snapshot_is_rejected_after_expiry(self):
        now=datetime(2027,2,7,0,0,tzinfo=timezone.utc)
        with self.assertRaisesRegex(RuntimeError,"snapshot expired"):
            pdl.verified_schedule_snapshot(now)

    def test_provider_failure_preserves_last_good_predictions_and_marks_status_stale(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            predictions = root / "pdl_predictions.json"
            status = root / "pdl_status.json"
            original = '[{"event_id":"last-good","paper_only":true}]\n'
            predictions.write_text(original, encoding="utf-8")
            status.write_text(json.dumps({"updated_at":"2026-10-24T09:41:33+00:00","status":"CURRENT","historical_rows":61}), encoding="utf-8")
            with patch.object(pdl, "DATA", root), patch.object(pdl, "history", side_effect=RuntimeError("HTTP 403 provider blocked")), contextlib.redirect_stdout(io.StringIO()):
                pdl.main()
            self.assertEqual(predictions.read_text(encoding="utf-8"), original)
            result = json.loads(status.read_text(encoding="utf-8"))
            self.assertEqual(result["status"], "STALE_SOURCE_UNAVAILABLE")
            self.assertEqual(result["last_successful_update_at"], "2026-10-24T09:41:33+00:00")
            self.assertIn("HTTP 403", result["last_error"])
            self.assertTrue(result["preserved_last_known_good_predictions"])

    def test_missing_fixture_source_does_not_publish_empty_current_feed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            predictions = root / "pdl_predictions.json"
            status = root / "pdl_status.json"
            original = '[{"event_id":"last-good","paper_only":true}]\n'
            predictions.write_text(original, encoding="utf-8")
            status.write_text(json.dumps({"updated_at":"2026-10-24T09:41:33+00:00","status":"CURRENT"}), encoding="utf-8")
            hist = [{"home_score":1,"away_score":0,"start_time":"2026-10-20T12:00:00+00:00","home":"Home","away":"Away"}]
            with patch.object(pdl, "DATA", root), patch.object(pdl, "history", return_value=(hist, "test")), patch.object(pdl, "upcoming", return_value=([], "none")), contextlib.redirect_stdout(io.StringIO()):
                pdl.main()
            self.assertEqual(predictions.read_text(encoding="utf-8"), original)
            result = json.loads(status.read_text(encoding="utf-8"))
            self.assertEqual(result["status"], "STALE_SOURCE_UNAVAILABLE")
            self.assertIn("fixture sources are unavailable", result["last_error"])

    def test_future_only_excludes_past_and_invalid_fixtures(self):
        now = datetime(2026, 10, 27, 12, 0, tzinfo=timezone.utc)
        rows = [
            {"event_id":"past", "start_time":"2026-10-26T12:00:00+00:00"},
            {"event_id":"future", "start_time":"2026-10-28T12:00:00+00:00"},
            {"event_id":"invalid", "start_time":"not-a-date"},
        ]
        self.assertEqual([row["event_id"] for row in pdl.future_only(rows, now)], ["future"])

    def test_partial_fixture_fallback_is_blocked_when_full_schedules_are_unavailable(self):
        now = datetime(2026, 10, 27, 12, 0, tzinfo=timezone.utc)
        past = [{"event_id":"past", "start_time":"2026-10-26T12:00:00+00:00", "home":"Past Home U21", "away":"Past Away U21"}]
        future = [{"event_id":"future", "start_time":"2026-10-28T12:00:00+00:00", "home":"Future Home U21", "away":"Future Away U21"}]
        with patch.object(pdl, "yallasport_upcoming", side_effect=RuntimeError("fixture source test")), \
             patch.object(pdl, "truescores_upcoming", side_effect=RuntimeError("fixture source test")), \
             patch.object(pdl, "sportybet_upcoming", return_value=past), \
             patch.object(pdl, "betstudy_upcoming", return_value=future), \
             patch.object(pdl, "verified_schedule_snapshot", side_effect=RuntimeError("snapshot deliberately unavailable")):
            with self.assertRaisesRegex(RuntimeError,"Full-schedule coverage gate blocked a partial PDL feed"):
                pdl.upcoming(now)
        self.assertTrue(any(row["status"]=="ERROR" for row in pdl.LAST_UPCOMING_SOURCE_DIAGNOSTICS))

    def test_history_uses_verified_results_snapshot_if_betstudy_is_blocked(self):
        with patch.object(pdl,"betstudy_history",side_effect=RuntimeError("HTTP 403 BetStudy")):
            rows,source=pdl.history()
        self.assertEqual(source,"YallaSport results snapshot as of 2026-12-22")
        self.assertGreaterEqual(len(rows),80)
        self.assertTrue(all(row["home_score"] is not None and row["away_score"] is not None for row in rows))
        self.assertTrue(any("Verified Yalla Sport result snapshot" in row["source"] for row in rows))

    def test_verified_results_snapshot_is_rejected_after_expiry(self):
        now=datetime(2027,2,7,0,0,tzinfo=timezone.utc)
        with self.assertRaisesRegex(RuntimeError,"results snapshot expired"):
            pdl.verified_results_snapshot(now)

    def test_blocked_sofascore_fallback_is_not_called_and_primary_error_is_preserved(self):
        with patch.object(pdl, "betstudy_history", side_effect=RuntimeError("HTTP 403 BetStudy")), \
             patch.object(pdl, "verified_results_snapshot", side_effect=RuntimeError("snapshot unavailable")):
            with self.assertRaisesRegex(RuntimeError, "BetStudy history unavailable: HTTP 403 BetStudy"):
                pdl.history()

    def test_success_marks_feed_current_and_writes_new_predictions(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            predictions = root / "pdl_predictions.json"
            status = root / "pdl_status.json"
            hist = [{"home_score":1,"away_score":0,"start_time":"2026-10-20T12:00:00+00:00","home":"Home","away":"Away"}]
            future = [{"event_id":"fresh-fixture","start_time":"2026-10-30T12:00:00+00:00","home":"Home","away":"Away"}]
            with patch.object(pdl, "DATA", root), patch.object(pdl, "history", return_value=(hist, "test-history")), patch.object(pdl, "upcoming", return_value=(future, "test-fixtures")), contextlib.redirect_stdout(io.StringIO()):
                pdl.main()
            result = json.loads(status.read_text(encoding="utf-8"))
            rows = json.loads(predictions.read_text(encoding="utf-8"))
            self.assertEqual(result["status"], "CURRENT")
            self.assertEqual(result["current_upcoming"], 1)
            self.assertEqual(rows[0]["event_id"], "fresh-fixture")


if __name__ == "__main__":
    unittest.main()
