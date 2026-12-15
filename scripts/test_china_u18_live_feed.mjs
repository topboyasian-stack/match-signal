import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const root = new URL("../", import.meta.url);
const read = (path) => fs.readFileSync(new URL(path, root), "utf8");
const archive = JSON.parse(read("data/china_u18_history.json"));
const ui = read("china-u18.js");
const page = read("china-u18.html");

assert.match(page, /ticket-drawer\.js\?v=20261110-tennis-set-winner2/);
assert.match(page, /china-u18\.js\?v=20261215-archive-walkforward2/);

function makeEvent({ id, home, away, tournament, hoursAhead = 8 }) {
  return {
    event_id: id,
    home,
    away,
    tournament,
    tournament_id: /NBA/i.test(tournament) ? "sr:tournament:132" : "sr:tournament:test-u18",
    start_time: new Date(Date.now() + hoursAhead * 60 * 60 * 1000).toISOString(),
    fetched_at: new Date().toISOString(),
    markets: [
      {
        id: "219",
        name: "Winner (incl. overtime)",
        specifier: "",
        status: "0",
        outcomes: [
          { id: "4", name: "Home", odds: 1.75, active: true },
          { id: "5", name: "Away", odds: 2.10, active: true },
        ],
      },
      {
        id: "225",
        name: "Over/Under (incl. overtime)",
        specifier: "total=172.5",
        status: "0",
        outcomes: [
          { id: "12", name: "Over 172.5", odds: 1.91, active: true },
          { id: "13", name: "Under 172.5", odds: 1.89, active: true },
        ],
      },
      // An ordinary regular-time total must never be substituted for market 225.
      {
        id: "18",
        name: "Over/Under",
        specifier: "total=170.5",
        status: "0",
        outcomes: [
          { id: "12", name: "Over 170.5", odds: 1.90, active: true },
          { id: "13", name: "Under 170.5", odds: 1.90, active: true },
        ],
      },
    ],
  };
}

async function render(events) {
  const elements = new Map();
  const requestUrls = [];
  let domReady;
  function getElementById(id) {
    if (!elements.has(id)) {
      elements.set(id, {
        id, value: "", textContent: "", innerHTML: "", hidden: false, handlers: {}, dataset: {},
        addEventListener(type, callback) { this.handlers[type] = callback; },
      });
    }
    return elements.get(id);
  }
  const documentMock = {
    getElementById,
    addEventListener(type, callback) {
      if (type === "DOMContentLoaded") domReady = callback;
    },
  };
  const fetchMock = async (input) => {
    const url = String(input);
    requestUrls.push(url);
    if (url.includes("china_u18_history.json")) {
      return { ok: true, json: async () => archive };
    }
    if (url.includes("/api/sportybet-basketball")) {
      return {
        ok: true,
        json: async () => ({
          ok: true,
          fetched_at: new Date().toISOString(),
          event_count: events.length,
          total_market_event_count: events.filter((event) => event.markets.some((market) => String(market.id) === "225")).length,
          catalogue_page_has_more: false,
          events,
        }),
      };
    }
    return { ok: false, status: 404, json: async () => ({}) };
  };
  vm.runInNewContext(ui, { document: documentMock, fetch: fetchMock });
  assert.equal(typeof domReady, "function", "China U18 renderer registers its DOM-ready handler.");
  await domReady();
  return { elements, requestUrls };
}

const youthEvent = makeEvent({
  id: "sr:match:test-u18",
  home: "China U18",
  away: "Australia U18",
  tournament: "FIBA U18 Asia Cup",
});
const youth = await render([youthEvent]);
const youthHtml = youth.elements.get("upcomingFixtures").innerHTML;

assert.equal(youth.elements.get("archiveGames").textContent, "40");
assert.match(youthHtml, /China U18 vs Australia U18/);
assert.match(youthHtml, /Market 219 · Winner incl\. OT/);
assert.match(youthHtml, /Market 225 · Full game incl\. OT/);
assert.match(youthHtml, /Over 172\.5 @ 1\.91/);
assert.match(youthHtml, /Under 172\.5 @ 1\.89/);
assert.match(youthHtml, /data-ticket-market="winner"/);
assert.match(youthHtml, /data-ticket-market="total"/);
assert.match(youthHtml, /data-ticket-market-id="219"/);
assert.match(youthHtml, /data-ticket-market-id="225"/);
assert.ok(!youthHtml.includes("Over 170.5 @ 1.90"), "Regular-time market 18 must not be offered as a full-game O/U ticket.");
assert.ok(youth.requestUrls.some((url) => url.includes("all=true") && url.includes("timeline=168")),
  "The live youth desk must query the current SportyBet basketball catalogue, not the stale static football prediction feed.");

const nbaEvent = makeEvent({
  id: "sr:match:test-nba",
  home: "Cleveland Cavaliers",
  away: "San Antonio Spurs",
  tournament: "NBA",
});
const nbaOnly = await render([nbaEvent]);
const nbaOnlyHtml = nbaOnly.elements.get("upcomingFixtures").innerHTML;
assert.match(nbaOnlyHtml, /No future U18\/youth fixture is currently listed/);
assert.match(nbaOnlyHtml, /Cleveland Cavaliers vs San Antonio Spurs/);
assert.match(nbaOnlyHtml, /Market 225 · Full game incl\. OT/);
assert.match(nbaOnlyHtml, /NBA totals are visible for research/);
assert.match(nbaOnlyHtml, /Over 172\.5 @ 1\.91/);
assert.ok(!nbaOnlyHtml.includes('data-ticket-market="total"'), "NBA total odds must remain visible but must not be added to the shared ticket while the release gate is locked.");
assert.ok(!nbaOnlyHtml.includes("China U18 vs Australia U18"), "An NBA fixture must not be mislabeled as a China U18 fixture.");

const empty = await render([]);
assert.match(empty.elements.get("upcomingFixtures").innerHTML, /No upcoming basketball fixture could be confirmed/);

console.log("China U18 live feed contract passed: exact 219/225 markets, shared-ticket metadata, U18 priority, no NBA-to-U18 mislabeling, and empty-feed fallback.");
