import json, unittest
from unittest.mock import patch
from datetime import datetime, timezone
from pathlib import Path
from national_youth_womens_games_live import SCOREBOARD_URL, fixture_id, all_fixtures, build_predictions, load_context, parse_scoreboard_results, settle_predictions
from calibration import _observations

DATA=Path(__file__).resolve().parents[1]/"data"/"national_youth_womens_games_2026_research.json"
class LiveYouthTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls): cls.research=json.loads(DATA.read_text(encoding="utf-8"))
 def test_future_fixtures_are_stable_research_only_rows(self):
  c={"research":self.research,"fixtures":all_fixtures(self.research),"results":self.research["verified_current_tournament_results"],"source_status":{}}
  rows=build_predictions(c,now=datetime(2026,12,15,5,0,tzinfo=timezone.utc))
  self.assertEqual(len(rows),20); self.assertEqual(len({x["event_id"] for x in rows}),20)
  self.assertTrue(all(x["research_only"] and not x["betting_qualified"] and not x["qualified_for_builder"] for x in rows))
  self.assertTrue(all(abs(sum(x["probabilities"].values())-1)<.002 for x in rows))
  self.assertTrue(all(abs(x["markets"]["over_under"]["over"]+x["markets"]["over_under"]["under"]-1)<.002 for x in rows))
 def test_score_refresh_requires_elapsed_time_and_pair(self):
  fs=[{"date":"2026-12-15","group":"A","round":1,"home":"Chongqing U18 Women","away":"Tianjin U18 Women","kickoff_utc":"2026-12-15T02:00:00Z"},
      {"date":"2026-12-15","group":"C","round":1,"home":"Guangdong U18 Women","away":"Hunan U18 Women","kickoff_utc":"2026-12-15T07:00:00Z"}]
  page="<div>National Youth Women's Football Games Matches 2026</div><div>15 Dec 10:00 Chongqing U18 Women 4 - 0 Tianjin U18 W</div><div>15 Dec 15:00 Guangdong U18 Women - Hunan U18 Women</div><div>Standings</div>"
  got=parse_scoreboard_results(page,fs,now=datetime(2026,12,15,5,0,tzinfo=timezone.utc))
  self.assertEqual(len(got),1); self.assertEqual((got[0]["home_goals"],got[0]["away_goals"]),(4,0)); self.assertEqual(got[0]["source_url"],SCOREBOARD_URL)
 def test_saved_group_stage_forecasts_can_be_settled_from_reconciled_archive(self):
  history_path=DATA.parent/"prediction_history.json"
  history=json.loads(history_path.read_text(encoding="utf-8"))
  cohort=[dict(x) for x in history if isinstance(x,dict) and x.get("league")=="National Youth Women's Football Games" and x.get("research_only")]
  self.assertEqual(len(cohort),16)
  ctx={"results":self.research["verified_current_tournament_results"]}
  got=settle_predictions(cohort,ctx,now=datetime(2026,12,27,20,0,tzinfo=timezone.utc))
  self.assertEqual(sum(bool(x.get("settled")) for x in got),16)
  self.assertEqual(len({x.get("event_id") for x in got}),16)
  self.assertTrue(all(x.get("final_score") and x.get("settlement_source") for x in got))
  self.assertFalse(any(x.get("betting_qualified") or x.get("qualified_for_builder") for x in got))
  self.assertEqual(sum(bool(x.get("correct")) for x in got),12)

 def test_settlement_matches_exact_event(self):
  f={"date":"2026-12-17","group":"D","round":2,"home":"Henan U18 Women","away":"Shanghai U18 Women","kickoff_utc":"2026-12-17T07:00:00Z"}; eid=fixture_id(f)
  row={"sport":"football","league":"National Youth Women's Football Games","event_id":eid,"research_only":True,"start_time":f["kickoff_utc"],"pick":"p2","probabilities":{"p1":.15,"draw":.2,"p2":.65},"markets":{"over_under":{"line":2.5,"pick":"over"}}}
  res={**f,"event_id":eid,"home_goals":0,"away_goals":3,"source_url":SCOREBOARD_URL}
  got=settle_predictions([row],{"results":[res]},now=datetime(2026,12,17,10,0,tzinfo=timezone.utc))[0]
  self.assertTrue(got["settled"]); self.assertTrue(got["correct"]); self.assertTrue(got["actual_markets"]["over_under_correct"])
 def test_research_results_do_not_enter_production_calibration(self):
  now=datetime(2026,12,15,8,0,tzinfo=timezone.utc)
  history=[
   {"sport":"football","settled":True,"research_only":True,"league":"National Youth Women's Football Games","probabilities":{"p1":.8,"draw":.1,"p2":.1},"pick":"p1","correct":False},
   {"sport":"football","settled":True,"league":"Premier League","probabilities":{"p1":.8,"draw":.1,"p2":.1},"pick":"p1","correct":True},
  ]
  observations=_observations(history,"football:1x2",now)
  self.assertEqual(len(observations),1)
  self.assertEqual(observations[0][1],1.0)
 @patch("national_youth_womens_games_live.SESSION.get", side_effect=RuntimeError("offline test"))
 def test_scoreboard_unavailability_falls_back(self, _mock_get):
  c=load_context(DATA,now=datetime(2026,12,15,5,0,tzinfo=timezone.utc))
  self.assertEqual(c["source_status"]["refresh_status"],"degraded_using_pinned_results")
if __name__=="__main__": unittest.main()
