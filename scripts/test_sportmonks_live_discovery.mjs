import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import vm from "node:vm";
import { onRequestGet } from "../functions/api/ball-tracking.js";

const liveHTML = await readFile(new URL("../live.html", import.meta.url), "utf8");
const inlineScript = liveHTML.match(/<script>\s*([\s\S]*?)<\/script>/);
const trackerSource = await readFile(new URL("../match-tracker-v2.js", import.meta.url), "utf8");
new vm.Script(trackerSource, { filename: "match-tracker-v2.js" });
assert.ok(trackerSource.includes("startsWith('sportmonks-')"), "Sportmonks fixtures must resolve in the linked live tracker");
assert.ok(trackerSource.includes("api/ball-tracking?mode=live-fixtures"), "The linked tracker must resolve its native Sportmonks fixture identity");
assert.ok(trackerSource.includes("NCAAW:'womens-college-basketball'"), "Tracker must retain NCAAW basketball coverage");

assert.ok(inlineScript, "Live Desk should contain its inline controller");
new vm.Script(inlineScript[1], { filename: "live.html inline controller" });
assert.ok(liveHTML.includes("['NBA','nba']"), "NBA coverage must remain enabled");
assert.ok(liveHTML.includes("['NCAAW','womens-college-basketball']"), "NCAAW basketball coverage must remain enabled");
assert.ok(liveHTML.includes("mode','live-fixtures"), "Live Desk must request Sportmonks plan-covered football fixtures");

const originalFetch = globalThis.fetch;
const token = "sportmonks-test-token";
let lastRequest = null;

function makeFixture({
  id,
  leagueId,
  leagueName,
  stateName,
  stateShort,
  stateDeveloperName,
  homeScore,
  awayScore,
}) {
  return {
    id,
    name: "Celtic FC vs Rangers FC",
    league_id: leagueId,
    starting_at: "2026-12-20 17:00:00",
    starting_at_timestamp: 1797786000,
    league: { id: leagueId, name: leagueName },
    state: { name: stateName, short_name: stateShort, developer_name: stateDeveloperName },
    participants: [
      { id: id * 10 + 1, name: "Celtic FC", meta: { location: "home" } },
      { id: id * 10 + 2, name: "Rangers FC", meta: { location: "away" } },
    ],
    scores: [
      {
        participant_id: id * 10 + 1,
        type_id: 1525,
        description: "CURRENT",
        score: { goals: homeScore, participant: "home" },
      },
      {
        participant_id: id * 10 + 2,
        type_id: 1525,
        description: "CURRENT",
        score: { goals: awayScore, participant: "away" },
      },
    ],
  };
}

try {
  globalThis.fetch = async (input) => {
    lastRequest = new URL(String(input));
    assert.equal(lastRequest.searchParams.get("api_token"), token);
    if (lastRequest.pathname === "/v3/my/leagues") {
      return new Response(JSON.stringify({
        data: [
          { id: 501, name: "Premiership" },
          { id: 271, name: "Superliga" },
          { id: 501, name: "Premiership" },
        ],
      }), { status: 200, headers: { "Content-Type": "application/json" } });
    }
    assert.equal(lastRequest.pathname, "/v3/football/livescores/inplay");
    assert.equal(lastRequest.searchParams.get("include"), "league;participants;scores;state");
    return new Response(JSON.stringify({
      data: [
        makeFixture({
          id: 11, leagueId: 501, leagueName: "Premiership",
          stateName: "1st Half", stateShort: "1H", stateDeveloperName: "INPLAY_1ST_HALF",
          homeScore: 2, awayScore: 1,
        }),
        makeFixture({
          id: 12, leagueId: 501, leagueName: "Premiership",
          stateName: "Full Time", stateShort: "FT", stateDeveloperName: "FT",
          homeScore: 3, awayScore: 2,
        }),
        makeFixture({
          id: 13, leagueId: 271, leagueName: "Superliga",
          stateName: "Not Started", stateShort: "NS", stateDeveloperName: "NS",
          homeScore: 0, awayScore: 0,
        }),
        makeFixture({
          id: 14, leagueId: 999, leagueName: "Out-of-plan League",
          stateName: "1st Half", stateShort: "1H", stateDeveloperName: "INPLAY_1ST_HALF",
          homeScore: 1, awayScore: 1,
        }),
      ],
    }), { status: 200, headers: { "Content-Type": "application/json" } });
  };

  const request = new Request("https://match-signal.pages.dev/api/ball-tracking?mode=live-fixtures");
  const response = await onRequestGet({ request, env: { SPORTMONKS_API_TOKEN: token } });
  const body = await response.json();

  assert.equal(response.status, 200);
  assert.equal(body.ok, true);
  assert.equal(body.provider, "Sportmonks");
  assert.equal(body.mode, "live-fixtures");
  assert.equal(body.count, 1, "Only an actually in-play fixture should be returned");
  assert.equal(body.fixtures[0].id, "11");
  assert.equal(body.fixtures[0].league_name, "Premiership");
  assert.equal(body.fixtures[0].home, "Celtic FC");
  assert.equal(body.fixtures[0].away, "Rangers FC");
  assert.equal(body.fixtures[0].home_score, "2");
  assert.equal(body.fixtures[0].away_score, "1");
  assert.deepEqual(body.leagues, [{ id: "501", name: "Premiership" }]);
  assert.ok(!JSON.stringify(body).includes(token), "The API token must never appear in its response");
  assert.ok(lastRequest, "The provider endpoint should be called");

  const accountLeaguesRequest = new Request("https://match-signal.pages.dev/api/ball-tracking?mode=account-leagues");
  const accountLeaguesResponse = await onRequestGet({ request: accountLeaguesRequest, env: { SPORTMONKS_API_TOKEN: token } });
  const accountLeaguesBody = await accountLeaguesResponse.json();
  assert.equal(accountLeaguesResponse.status, 200);
  assert.equal(accountLeaguesBody.ok, true);
  assert.equal(accountLeaguesBody.mode, "account-leagues");
  assert.deepEqual(accountLeaguesBody.leagues, [
    { id: "501", name: "Premiership" },
    { id: "271", name: "Superliga" },
  ], "The entitlement feed should be deduplicated and sorted from the current account response");
  assert.ok(!JSON.stringify(accountLeaguesBody).includes(token), "The API token must never appear in the account leagues response");

  const missingToken = await onRequestGet({
    request,
    env: {},
  });
  const missingBody = await missingToken.json();
  assert.equal(missingToken.status, 503);
  assert.equal(missingBody.code, "BALL_TRACKING_PROVIDER_NOT_CONFIGURED");

  globalThis.fetch = async () => new Response("forbidden", { status: 403 });
  const diagnosticRequest = new Request("https://match-signal.pages.dev/api/ball-tracking?mode=live-fixtures&diagnostic=1");
  const denied = await onRequestGet({
    request: diagnosticRequest,
    env: { SPORTMONKS_API_TOKEN: token },
  });
  const deniedBody = await denied.json();
  assert.equal(deniedBody.code, "BALL_TRACKING_PROVIDER_ACCESS_DENIED");
  assert.equal(deniedBody.diagnostic.upstream_status, 403);

  const accountDeniedPaths = [];
  globalThis.fetch = async (input) => {
    const requestUrl = new URL(String(input));
    accountDeniedPaths.push(requestUrl.pathname);
    return new Response("forbidden", { status: 403 });
  };
  const failClosedRequest = new Request("https://match-signal.pages.dev/api/ball-tracking?mode=live-fixtures&diagnostic=1");
  const failClosedResponse = await onRequestGet({
    request: failClosedRequest,
    env: { SPORTMONKS_API_TOKEN: token },
  });
  const failClosedBody = await failClosedResponse.json();
  assert.equal(failClosedBody.code, "BALL_TRACKING_PROVIDER_ACCESS_DENIED");
  assert.deepEqual(accountDeniedPaths, ["/v3/my/leagues"], "A denied account-league lookup must stop before requesting or exposing live fixtures");

  console.log("Sportmonks Live Desk discovery contract passed.");
} finally {
  globalThis.fetch = originalFetch;
}
