import assert from "node:assert/strict";
import { onRequestGet } from "../functions/api/sportybet-basketball.js";

const originalFetch = globalThis.fetch;
const originalCachesDescriptor = Object.getOwnPropertyDescriptor(globalThis, "caches");
const cacheEntries = new Map();
const fakeCache = {
  async match(request) {
    const response = cacheEntries.get(String(request.url));
    return response ? response.clone() : undefined;
  },
  async put(request, response) {
    cacheEntries.set(String(request.url), response.clone());
  },
  async delete(request) {
    return cacheEntries.delete(String(request.url));
  },
};
Object.defineProperty(globalThis, "caches", {
  configurable: true,
  writable: true,
  value: { default: fakeCache },
});

let upstreamMode = "success";
let upstreamCalls = 0;
const future = Date.now() + 6 * 60 * 60 * 1000;
const mockYouthEvent = {
  eventId: "sr:match:mock-u18",
  estimateStartTime: future,
  homeTeamName: "China U18",
  awayTeamName: "Australia U18",
  tournamentId: "sr:tournament:mock-u18",
  tournamentName: "FIBA U18 Asia Cup",
  markets: [
    {
      id: "219",
      desc: "Winner (incl. overtime)",
      status: 0,
      outcomes: [
        { id: "4", desc: "Home", odds: 1.75, isActive: 1 },
        { id: "5", desc: "Away", odds: 2.10, isActive: 1 },
      ],
    },
    {
      id: "225",
      desc: "Over/Under (incl. overtime)",
      specifier: "total=172.5",
      status: 0,
      outcomes: [
        { id: "12", desc: "Over 172.5", odds: 1.91, isActive: 1 },
        { id: "13", desc: "Under 172.5", odds: 1.89, isActive: 1 },
      ],
    },
  ],
};

globalThis.fetch = async (input) => {
  upstreamCalls += 1;
  const url = String(input);
  if (upstreamMode === "rate-limited") {
    return new Response(JSON.stringify({
      bizCode: 19411,
      message: "Rate Limit Exceeded",
    }), { status: 200, headers: { "Content-Type": "application/json" } });
  }
  if (url.includes("wapConfigurableUpcomingEvents")) {
    return new Response(JSON.stringify({
      bizCode: 10000,
      data: [mockYouthEvent],
    }), { status: 200, headers: { "Content-Type": "application/json" } });
  }
  return new Response(JSON.stringify({
    bizCode: 19411,
    message: "Rate Limit Exceeded",
  }), { status: 200, headers: { "Content-Type": "application/json" } });
};

async function get(query) {
  const request = new Request("https://match-signal.pages.dev/api/sportybet-basketball?" + query);
  return onRequestGet({ request });
}

try {
  const first = await get("all=true&pageSize=100&pageNum=1&timeline=168&_t=111");
  const firstBody = await first.json();
  assert.equal(firstBody.ok, true);
  assert.equal(firstBody.event_count, 1, "Alternate WAP event fields must normalize into a fixture.");
  assert.equal(firstBody.normalized_source_event_count, 1);
  assert.equal(firstBody.skipped_missing_event_id, 0);
  assert.equal(firstBody.skipped_missing_kickoff, 0);
  const event = firstBody.events[0];
  assert.equal(event.event_id, "sr:match:mock-u18");
  assert.equal(event.home, "China U18");
  assert.equal(event.away, "Australia U18");
  assert.equal(event.tournament, "FIBA U18 Asia Cup");
  assert.equal(event.tournament_id, "sr:tournament:mock-u18");
  assert.ok(event.markets.some((market) =>
    market.id === "219" &&
    market.outcomes.some((outcome) => outcome.name === "Home" && outcome.odds === 1.75)
  ));
  assert.ok(event.markets.some((market) =>
    market.id === "225" &&
    market.specifier === "total=172.5" &&
    market.outcomes.some((outcome) => outcome.name === "Over 172.5" && outcome.odds === 1.91) &&
    market.outcomes.some((outcome) => outcome.name === "Under 172.5" && outcome.odds === 1.89)
  ), "Exact market-225 Over and Under prices must survive normalization.");

  const callsAfterFreshCapture = upstreamCalls;
  const duplicate = await get("all=true&pageSize=100&pageNum=1&timeline=168&_t=222");
  const duplicateBody = await duplicate.json();
  assert.equal(duplicateBody.event_count, 1);
  assert.equal(duplicate.headers.get("X-Match-Signal-Cache"), "HIT");
  assert.equal(upstreamCalls, callsAfterFreshCapture, "A different browser cache-buster must not re-query SportyBet.");

  // Remove only the short-lived cache entry. The separate captured snapshot remains,
  // so a rate-limited refresh may show it as stale research but must mark it explicitly.
  const freshKey = "https://match-signal.pages.dev/api/sportybet-basketball?all=true&pageSize=100&pageNum=1&timeline=168";
  cacheEntries.delete(freshKey);
  upstreamMode = "rate-limited";
  const fallback = await get("all=true&pageSize=100&pageNum=1&timeline=168&_t=333");
  const fallbackBody = await fallback.json();
  assert.equal(fallbackBody.stale, true);
  assert.equal(fallbackBody.quote_freshness, "STALE_FALLBACK");
  assert.equal(fallback.headers.get("X-Match-Signal-Cache"), "STALE_FALLBACK");
  assert.equal(fallbackBody.events[0].feed_stale, true, "Stale source values must be explicitly marked non-current.");

  // The default feed must remain NBA-scoped; the same youth fixture cannot leak into it.
  upstreamMode = "success";
  const nbaDefault = await get("pageSize=100&pageNum=1&timeline=168&_t=444");
  const nbaBody = await nbaDefault.json();
  assert.equal(nbaBody.event_count, 0, "Youth events must not enter the default NBA-only endpoint.");

  console.log("SportyBet basketball feed passed: WAP normalization, exact 219/225 lines, canonical cache, stale-read-only fallback, and NBA-only default scope.");
} finally {
  globalThis.fetch = originalFetch;
  if (originalCachesDescriptor) {
    Object.defineProperty(globalThis, "caches", originalCachesDescriptor);
  } else {
    delete globalThis.caches;
  }
}
