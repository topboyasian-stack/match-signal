import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
const root = new URL("../", import.meta.url);
const read = p => readFile(new URL(p, root), "utf8");
const [html, css, ui, api, workflow, booking, recorder, nbaRecorderWorkflow] = await Promise.all([
  read("basketball.html"), read("basketball-design.css"), read("basketball-live.js"),
  read("functions/api/sportybet-basketball.js"), read(".github/workflows/cloudflare-pages.yml"), read("functions/api/sportybet-basketball-booking.js"), read("scripts/record_nba_live_behavior.py"), read(".github/workflows/nba-live-observation.yml")
]);
const sharedBooking = await read("functions/api/sportybet-booking.js");
const [chinaU18Html, chinaU18Ui, liveBasketballFeed, sharedTicketDrawer] = await Promise.all([
  read("china-u18.html"), read("china-u18.js"), read("functions/api/sportybet-basketball.js"), read("ticket-drawer.js")
]);
assert.ok(html.includes("MS-BASKETBALL-DESK-2026.10.24-V11"), "Basketball must publish the new design marker");
assert.ok(ui.includes("https://raw.githubusercontent.com/topboyasian-stack/match-signal/main/") && ui.includes("cache:'no-store'"), "Basketball must prefer current main predictions and totals evidence over stale static deployment copies");
assert.ok(sharedBooking.includes("https://raw.githubusercontent.com/topboyasian-stack/match-signal/main/") && sharedBooking.includes("loadNbaReleaseContext"), "NBA ticket release checks must read the current main evidence and remain fail-closed when evidence cannot be loaded");
assert.ok(html.includes("core-workspaces-design.css?v=20261014-full-v1"), "Basketball must use the shared Match Signal design layer");
assert.ok(html.includes("basketball-live.js?v=20261104-nba-probability-cohort1"), "Basketball must load the shared-ticket totals renderer");
assert.ok(html.includes("winner-feed-fix=20261110"), "Basketball must force a cache-busted request for the repaired winner-prediction renderer");
assert.ok(html.includes("qualification of the separate totals market does not control whether winner estimates are displayed"), "Basketball winner estimates must remain visible independently of the totals ticket-release gate");
assert.ok(html.includes("basketball-design.css?v=20261024-builder-dark-v3"), "Basketball must load its latest contrast-corrected scoped design layer");
assert.ok(workflow.includes("MS-BASKETBALL-DESK-2026.10.24-V11") && workflow.includes("basketball-design.css?v=20261024-builder-dark-v3"), "Pages production smoke markers must match the current Basketball page and CSS versions");
assert.ok(workflow.includes("basketball-live.js?v=20261104-nba-probability-cohort1"), "Pages smoke tests must track the shared-ticket NBA renderer");
assert.ok(html.includes('id="msNav"') && html.includes('workspace-ui.js?v=20261023-basketball-nav1'), "Basketball must use the single shared site navigation");
for (const id of ["liveGames","upcomingGames","totalsBoard","finalResults","nbaTotalsLedger","performance","marketStatus","totalsStatus"]) assert.ok(html.includes('id="'+id+'"'), "Basketball must preserve renderer mount "+id);
assert.ok(css.includes("MATCH-SIGNAL-BASKETBALL-DESK-V1"), "Basketball scoped design marker missing");
assert.ok(css.includes("MATCH-SIGNAL-BASKETBALL-DARK-V3") && html.includes("basketball-design.css?v=20261024-builder-dark-v3"), "Basketball must deploy the cache-busted contrast/readability safety net");
assert.ok(css.includes("MATCH-SIGNAL-BASKETBALL-BUILDER-DARK-V1") && css.includes(".nba-builder-card") && css.includes("background:linear-gradient(145deg,#132231,#0e1822)"), "All four basketball builders must use the dark terminal theme");
assert.ok(css.includes("@media(max-width:480px)") && css.includes("@media(prefers-reduced-motion:reduce)") && css.includes(":focus-visible"), "Basketball design must remain responsive and accessible");
assert.ok(ui.includes("S.predictions.filter(function(p){return new Date(p.start_time).getTime()>now;})"), "Upcoming NBA totals must remain visible when the immutable model snapshot ages beyond six hours");
assert.ok(ui.includes("return !(e&&(e.completed||e.live))&&new Date(p.start_time).getTime()>now;"), "Upcoming NBA winner forecasts remain visible as stale-labelled context without admitting games after kickoff");
assert.ok(sharedBooking.includes("if (sport === 'basketball') return market === 'winner'") && sharedBooking.includes("? findBasketballWinnerSelection(leg,event)") && sharedBooking.includes(": findBasketballSelection(leg,event);"), "Final manual ticket construction must route NBA winners through market 219 and NBA totals through market 225");
assert.ok(ui.includes("function sportyBetWinner(p)") && ui.includes("String(m.id)==='219'") && ui.includes("nba-winner-add") && ui.includes('data-ticket-market="winner"') && ui.includes('data-ticket-market-id="219"'), "NBA winners must expose manual home/away selections only from fresh exact market-219 odds");
assert.ok(ui.includes("function mergeScoreboardDate(date,events)") && ui.includes("if(etDate(entry[1].date)===key)S.scores.delete(entry[0]);"), "A successful ESPN date refresh must replace that date's prior events so games cannot remain stuck in Upcoming or Live after provider status changes.");
assert.ok(ui.includes("function bestSportyBetTotalMarket(markets)") && ui.includes("String(m.id)") && ui.includes("225"), "Totals must select the explicit SportyBet market ID for full-game O/U including overtime");
assert.ok(ui.includes("function sportyBetTotalMarkets(markets)") && ui.includes("data-total-line-choice") && ui.includes("SELECTED_TOTAL_LINES"), "Basketball totals must expose live-feed alternative lines and use the selected line for the card and builder");
assert.ok(ui.includes("data-ms-ticket-add") && ui.includes("data-ticket-market=\"total\""), "NBA total selections must route into the single shared ticket");
assert.ok(ui.includes("Math.abs(a-b)<=45*60*1000"), "SportyBet quotes must match exact teams and near-identical kickoff times");
assert.ok(ui.includes("replace(/\\s+/g,' ')"), "NBA team-name normalization must collapse whitespace rather than match a literal backslash-s sequence");
assert.ok(ui.includes("Date.now()-fetched<=15*60*1000") && ui.includes("fresh:Number.isFinite(fetched)"), "Stale SportyBet quotes must be withheld while fresh quotes remain eligible");
assert.ok(ui.includes("winnerStatus") && html.includes('id="winnerStatus"'), "The basketball desk must report current NBA market-219 winner quote coverage");
assert.ok(ui.includes("Historical line is context only; no current lean or odds value is inferred.") && ui.includes("Current exact SportyBet event · full-game total market 225"), "Totals must withhold stale prices and clearly label only exact current SportyBet quotes");
assert.ok(ui.includes("edge=fresh&&modelFresh&&Number.isFinite(expected)&&line!=null?expected-line:null") && ui.includes("historical line not used for lean"), "Historical lines must never produce a current model lean or edge");
assert.ok(ui.includes("modelFresh=nbaPredictionFresh(p,now).fresh") && ui.includes("function nbaPredictionFresh(prediction,now)") && ui.includes("OLDER_THAN_SIX_HOURS") && ui.includes("STALE_PREGAME_BASELINE") && ui.includes("edge=fresh&&modelFresh&&Number.isFinite(expected)&&line!=null?expected-line:null") && ui.includes("stale projection · refresh required"), "NBA projections and live estimates must fail closed when the pre-game snapshot is older than six hours or undated");
assert.ok(api.includes("sportId:'sr:sport:2'"), "SportyBet basketball feed must request the basketball sport ID");
assert.ok(api.includes("210,219") && api.includes("winner_market_event_count"), "SportyBet NBA feed must request and count the two-way market-219 winner feed");
assert.ok(ui.includes("d.catalogue_page_has_more!==true"), "NBA feed paging must follow the raw provider pagination signal instead of filtered NBA page length");
assert.ok(api.includes("https://www.sportybet.com"), "SportyBet feed must fall back to the direct Nigeria endpoint if the proxy rejects basketball");
assert.ok(api.includes("const STANDARD_MARKET_IDS='1,18,10,29,11,26,36,14,60100,186,189,202,204,210,219'") && api.includes("marketId:'225'"), "Feed must request the provider's supported standard market list and probe O/U incl overtime separately");
assert.ok(api.includes("/api/ng/factsCenter/wapConfigurableUpcomingEvents"), "Feed must have a supported SportyBet upcoming-event fallback");
assert.ok(ui.includes("suspend|closed|inactive|settled|unavailable|stop"), "Suspended or closed SportyBet total markets must be withheld");
assert.ok(ui.includes("function bestSportyBetTotalMarket(markets)") && ui.includes("balance=Math.abs(Math.log") && ui.includes("status!=='0'"), "Totals must choose an active, balanced mainline instead of the first alternate line and reject non-open numeric statuses");
assert.ok(api.includes("total_including_overtime:'225'"), "API contract must explicitly identify total incl overtime");
assert.ok(workflow.includes("node scripts/test_basketball_desk_contract.mjs"), "Deployment must execute Basketball contract tests");
assert.ok(workflow.includes("const SMOKE_REQUEST_TIMEOUT_MS = 15000") && workflow.includes("AbortSignal.timeout(SMOKE_REQUEST_TIMEOUT_MS)"), "Production smoke requests must be individually time-bounded.");
assert.ok(workflow.includes("timeout-minutes: 5"), "Production smoke job must have a bounded total timeout that accommodates Cloudflare propagation retries.");
assert.ok(workflow.includes("const LIVE_RESULTS_TIMEOUT_MS = 45000") && workflow.includes("LIVE_RESULTS_TIMEOUT_MS)"), "Slow historical result-provider checks must get their own bounded 45-second budget.");

assert.ok(html.includes("How to read this — one clear decision") && html.includes("Model at least 3 points above line"), "Totals page must explain how to choose Over, Under or no clear lean");
assert.ok(!html.includes('id="basketball-builders"') && !html.includes('id="basketballBuilderWorkspace"') && !html.includes("4 Odds Builders"), "Basketball must expose only the single floating ticket, not a separate multi-builder section");
assert.ok(ui.includes("function totalsLedgerHtml()") && ui.includes("data/nba_totals_ledger.json") && ui.includes("verifiedTotalRecord"), "NBA totals must read persistent settlement records and calculate accuracy only from decided settlements");
assert.ok(html.includes("PERSISTENT SETTLEMENT LEDGER"), "Basketball desk must expose retained totals settlements");
assert.ok(!ui.includes("BASKETBALL_BUILDERS") && !ui.includes("renderBuilders()") && !ui.includes("bindBasketballBuilders()"), "The old four-builder implementation must be removed");
assert.ok(ui.includes("function bindTotalLineChoices()") && ui.includes("data-total-line-choice"), "Alternative current SportyBet lines must remain selectable after removing the four builder slots");
assert.ok(ui.includes("data-ticket-model-qualified") && ui.includes("nbaTotalsReleaseQualified(S.totalsOos,S.totalsProbability,S.totalLedger,S.priceCaptureStatus)"), "The shared ticket must carry the full NBA release evidence with each selected total");
assert.ok(booking.includes("hosts=['https://mobile.sportybet.com','https://lite.sportybet.com','https://www.sportybet.com']") && booking.includes("official web hosts") && booking.includes("content-type") && booking.includes("unavailable_count"), "Share generation must try official SportyBet host variants sequentially and report diagnostics without fabricating codes");
assert.ok(booking.includes("fallback_direct_origin:true") && booking.includes("fallback_selections"), "Basketball booking must return verified selections for the same direct-origin fallback pattern as eFootball");
assert.ok(!ui.includes("directOriginBasketballShare") && ui.includes("canGenerate=qualified&&releaseQualified"), "Basketball selection must use the shared ticket and keep NBA release qualification enforced");
assert.ok(ui.includes("data-ms-ticket-add") && ui.includes("data-ticket-market=\"total\""), "NBA prediction cards must add their exact total selection to the common ticket");
assert.ok(booking.includes("host+'/api/ng/orders/share") && booking.includes("booking_code:share.code"), "Basketball booking endpoint must request and return a genuine SportyBet share code through official host variants");
assert.ok(booking.includes("leg.market_id||'225'") && booking.includes("SELECTIONS_CHANGED") && booking.includes("NON_STAKING_BETSLIP_PREPARATION"), "Basketball code generation must revalidate exact total market 225 and fail closed without staking");

assert.ok(/async function refreshSportyBet\(\)[\s\S]*pageSize=100&timeline=168&pageNum=/.test(ui), "Visible basketball desk must page through the full seven-day SportyBet feed instead of stopping at page one.");
assert.ok(ui.includes("d.catalogue_page_has_more!==true"), "SportyBet browser pagination must follow the proxy's raw catalogue pagination signal because NBA filtering may return short or empty pages before the catalogue ends.");
assert.ok(ui.includes("String(m.id||'')+'|'+String(m.specifier||'')"), "Duplicate SportyBet events must merge markets by market ID and specifier without dropping later-page prices.");
assert.ok(ui.includes("nba_live_current.json") && ui.includes("live_total_projection") && ui.includes("score_pace_total"), "Live desk must load the latest ESPN in-game observation and display a separate score-pace estimate.");
assert.ok(ui.includes("/apis/site/v2/sports/basketball/nba/summary") && ui.includes("./api/espn?path=") && ui.includes("await refreshLiveObservations();") && ui.includes("},45000)"), "Live desk must refresh current ESPN summaries after scoreboard updates on the 45-second browser cycle.");
assert.ok(ui.includes("function liveTotalProjection") && ui.includes("OVERTIME_CONTEXT_ONLY") && ui.includes("At least six minutes of game time"), "Live NBA projections must require a meaningful sample and withhold regulation estimates during overtime.");
assert.ok(ui.includes("publication_snapshot_verified===true") && ui.includes("roi_eligible===true") && ui.includes("quote_fresh_at_publication===true") && ui.includes("Legacy result-only accuracy"), "Legacy NBA total outcomes must remain separate from verified snapshot accuracy and ROI.");
assert.ok(ui.includes("function nbaTotalsReleaseQualified(evidence,probability,ledger,captureStatus)") && ui.includes("nba_totals_oos_value_test.json") && ui.includes("nba_totals_probability_value_experiment.json") && ui.includes("nba_totals_publication_snapshots.json") && ui.includes("NBA_TOTALS_FIXED_CUTOFF_V2") && ui.includes("prospective_clv_diagnostics") && ui.includes("roi_ci95_lower") && ui.includes("roi_vs_market_favorite") && !ui.includes("nba_oos_value_test.json"), "NBA totals release must require fixed-cutoff V2 evidence, exact-linked probability validation, prospective CLV, and the ROI/forecast gates.");
assert.ok(ui.includes("function nbaTotalRowQualified(prediction,evidence,probability,snapshots,currentMarket,ledger,captureStatus)") && ui.includes("publication_snapshot_verified===true") && ui.includes("bootstrap_95_lower_bound") && ui.includes('market_id==="225"'), "Each NBA totals selection must match a fresh current price pair, exact immutable snapshot, and preregistered value thresholds.");
assert.ok(ui.includes("lean=canGenerate?String(saved.pick||'').toUpperCase():'RESEARCH ONLY · NO BETTING LEAN'") && ui.includes("canGenerate=qualified&&releaseQualified"), "Only a globally released, exact-snapshot-qualified NBA side may be rendered as a betting lean.");
assert.ok(ui.includes("canGenerate=qualified&&releaseQualified") && ui.includes("data-ticket-model-qualified"), "NBA ticket legs must require the global release gate and per-row qualification before code generation.");
assert.ok(!html.includes("4 Odds Builders") && html.includes("ticket-drawer.js?v=20261215-market219persist1"), "Basketball must present the shared floating ticket as its only builder and load the current shared-ticket contract.");
assert.ok(ui.includes("predictionId=String(p.event_id||'')") && ui.includes("sportybetId=String(event.event_id||'')") && ui.includes("data-ticket-sportybet-event"), "NBA ticket markup must preserve separate ESPN prediction and SportyBet provider event IDs.");
assert.ok(ui.includes("uses_live_boxscore_stats") && ui.includes("home_possessions") && ui.includes("FGA, FTA, offensive rebounds and turnovers"), "Live desk must expose whether the total estimate actually consumed both teams’ live box-score possession inputs.");
assert.ok(ui.includes("Live behavior snapshot is stale or unavailable") && ui.includes("12*60*1000"), "Live insights must fail closed when the observation artifact is stale.");
assert.ok(ui.includes("Pregame probability is unchanged") && ui.includes("Paper research only"), "Live insights must preserve the pre-game forecast and research-only boundary.");
assert.ok(nbaRecorderWorkflow.includes("data/nba_live_current.json") && nbaRecorderWorkflow.includes("data/nba_live_observation_shards") && nbaRecorderWorkflow.includes("git add -A data/nba_live_observation_shards"), "NBA recorder must publish the compact live artifact alongside its bounded sharded audit history.");
assert.ok(recorder.includes("def live_total_projection") && recorder.includes("pace_total = live_total / elapsed * 48") && recorder.includes("pregame + 18") && recorder.includes("OVERTIME_CONTEXT_ONLY"), "NBA live projection must use score/clock pace, cap the live adjustment, and withhold regulation estimates in overtime.");
assert.ok(chinaU18Html.includes("MS-CHINA-U18-RESEARCH-2026.12.15-V1") &&
  chinaU18Html.includes("ticket-drawer.js?v=20261215-market219persist1") &&
  chinaU18Html.includes("Upcoming fixtures &amp; live SportyBet lines"),
  "China U18 desk must ship with the shared ticket drawer and honest live-feed wording.");
assert.ok(chinaU18Ui.includes("./api/sportybet-basketball") &&
  chinaU18Ui.includes("&all=true") &&
  chinaU18Ui.includes("data-ticket-market-id") &&
  chinaU18Ui.includes("marketsFor(event, \"225\")") &&
  chinaU18Ui.includes("No open market 225 lines"),
  "China U18 live board must capture SportyBet basketball fixtures and show only exact, open market-225 full-game lines.");
assert.ok(liveBasketballFeed.includes("allTournaments=String(u.searchParams.get('all')||'').toLowerCase()==='true'") &&
  liveBasketballFeed.includes("total_including_overtime:'225'") &&
  liveBasketballFeed.includes("attempts.push(await fetchCatalogue(requests[0]))") &&
  liveBasketballFeed.includes("attempts.push(await fetchCatalogue(requests[1]))") &&
  !liveBasketballFeed.includes("attempts=await Promise.all(requests.map"),
  "Basketball feed must expose all-tournament mode and request exact market 225 without the previous parallel upstream burst.");
assert.ok(sharedBooking.includes("BOOKING_FIXTURE_MATCHER_VERSION = 'sportybet-alias-v6'") &&
  sharedBooking.includes("const url = new URL('/api/sportybet-basketball?all=true&pageSize=100&pageNum='") &&
  sharedBooking.includes("payload?.stale === true") &&
  sharedBooking.includes("quote_freshness === 'STALE_FALLBACK'") &&
  !sharedBooking.includes("function isNbaTournamentEvent") &&
  !sharedBooking.includes("manualNbaTotalsPresent && !nbaReleaseContext") &&
  sharedBooking.includes("if (!manualMode && hasBasketballLeg)") &&
  sharedBooking.includes("findBasketballSelection"),
  "Manual Basketball tickets must reuse the freshly observed provider-feed cache key and reject stale snapshots; automated Builder Basketball stays behind the strict NBA release gate.");
assert.ok(sharedTicketDrawer.includes("if(item.sport==='basketball')return item.market==='winner'") &&
  sharedTicketDrawer.includes("String(item.market_id||'')==='219'"),
  "The shared ticket drawer must retain manual NBA market-219 winner legs on reload.");
console.log("Basketball desk contract passed: shared UI, scoped responsive design, exact SportyBet event matching, fresh totals, and separate timestamp-gated live score-pace insights.");
