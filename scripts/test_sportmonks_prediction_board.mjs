import assert from "node:assert/strict";
import { onRequestGet } from "../functions/api/ball-tracking.js";

const now = Date.now();
const isoDay = offset => {
  const date = new Date(now);
  date.setUTCDate(date.getUTCDate() + offset);
  return date.toISOString().slice(0, 10);
};
const stamp = offset => Math.floor((now + offset * 86400000) / 1000);
const participant = (id, name, side) => ({ id, name, meta: { location: side } });
function fixture({ id, leagueId = 11, home, away, homeGoals = null, awayGoals = null, offset = -1, stateId = 5, stateName = "Finished" }) {
  return {
    id,
    league_id: leagueId,
    league: { id: leagueId, name: leagueId === 11 ? "Monitored League A" : "Out-of-plan League" },
    name: home + " vs " + away,
    starting_at: isoDay(offset) + " 15:00:00",
    starting_at_timestamp: stamp(offset),
    state_id: stateId,
    state: { id: stateId, name: stateName, short_name: stateName },
    participants: [participant(id * 10 + 1, home, "home"), participant(id * 10 + 2, away, "away")],
    scores: homeGoals == null || awayGoals == null ? [] : [
      { participant_id: id * 10 + 1, type_id: 1525, description: "CURRENT", score: { goals: homeGoals } },
      { participant_id: id * 10 + 2, type_id: 1525, description: "CURRENT", score: { goals: awayGoals } }
    ]
  };
}
const historical = [
  fixture({ id: 1, home: "Home XI", away: "Opponent One", homeGoals: 2, awayGoals: 0, offset: -7 }),
  fixture({ id: 2, home: "Home XI", away: "Opponent Two", homeGoals: 1, awayGoals: 0, offset: -14 }),
  fixture({ id: 3, home: "Home XI", away: "Opponent Three", homeGoals: 3, awayGoals: 1, offset: -21 }),
  fixture({ id: 4, home: "Home XI", away: "Opponent Four", homeGoals: 2, awayGoals: 1, offset: -28 }),
  fixture({ id: 5, home: "Opponent Five", away: "Away FC", homeGoals: 1, awayGoals: 0, offset: -8 }),
  fixture({ id: 6, home: "Opponent Six", away: "Away FC", homeGoals: 3, awayGoals: 1, offset: -15 }),
  fixture({ id: 7, home: "Opponent Seven", away: "Away FC", homeGoals: 2, awayGoals: 1, offset: -22 }),
  fixture({ id: 8, home: "Opponent Eight", away: "Away FC", homeGoals: 2, awayGoals: 0, offset: -29 })
];
const future = fixture({ id: 100, home: "Home XI", away: "Away FC", offset: 1, stateId: 1, stateName: "Not Started" });
const outOfPlan = fixture({ id: 101, leagueId: 999, home: "Unentitled Home", away: "Unentitled Away", offset: 2, stateId: 1, stateName: "Not Started" });
const live = fixture({ id: 102, home: "Live Home", away: "Live Away", homeGoals: 1, awayGoals: 0, offset: 0, stateId: 2, stateName: "In Play" });

const originalFetch = globalThis.fetch;
globalThis.fetch = async input => {
  const url = new URL(String(input));
  if (url.pathname === "/v3/my/leagues") {
    return new Response(JSON.stringify({ data: [{ id: 11, name: "Monitored League A" }] }), { status: 200 });
  }
  if (url.pathname.includes("/fixtures/between/")) {
    return new Response(JSON.stringify({ data: [...historical, future, outOfPlan, live] }), { status: 200 });
  }
  throw new Error("Unexpected mocked upstream request: " + url.pathname);
};

try {
  const response = await onRequestGet({
    request: new Request("https://match-signal.pages.dev/api/ball-tracking?mode=prediction-board&diagnostic=1"),
    env: { SPORTMONKS_API_TOKEN: "test-token" }
  });
  const body = await response.json();
  assert.equal(response.status, 200);
  assert.equal(body.ok, true);
  assert.equal(body.league_count, 1);
  assert.equal(body.completed_fixtures_in_window, 8);
  assert.equal(body.predicted_fixture_count, 1);
  assert.equal(body.predictions[0].fixture_id, "100");
  assert.equal(body.predictions[0].league, "Monitored League A");
  assert.equal(body.predictions[0].research_only, true);
  assert.equal(body.predictions[0].betting_qualified, false);
  assert.equal(body.predictions[0].qualified_for_builder, false);
  assert.equal(body.predictions[0].bookmaker_odds, null);
  const probabilities = body.predictions[0].probabilities;
  assert.ok(Math.abs(probabilities.home + probabilities.draw + probabilities.away - 1) < 1e-9);
  assert.ok(Number.isFinite(body.predictions[0].expected_goals.home));
  assert.ok(Number.isFinite(body.predictions[0].expected_goals.away));
  assert.equal(body.predictions[0].evidence.home_team_completed_matches_in_window, 4);
  assert.equal(body.predictions[0].evidence.away_team_completed_matches_in_window, 4);
  assert.ok(!body.predictions.some(row => row.fixture_id === "101"), "unentitled league fixtures must be excluded");
  assert.ok(!body.predictions.some(row => row.fixture_id === "102"), "live games must not be republished as pre-match predictions");
  console.log("SportMonks research prediction board contract passed.");
} finally {
  globalThis.fetch = originalFetch;
}
