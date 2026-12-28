const API_ORIGIN = 'https://api.sportmonks.com/v3/football';
const JSON_HEADERS = {
  'Content-Type': 'application/json; charset=utf-8',
  'Cache-Control': 'no-store',
  'Access-Control-Allow-Origin': '*',
  'Access-Control-Allow-Methods': 'GET, OPTIONS',
  'Access-Control-Allow-Headers': 'Content-Type'
};

function json(body, status = 200, extraHeaders = {}) {
  return new Response(JSON.stringify(body), { status, headers: { ...JSON_HEADERS, ...extraHeaders } });
}

function normalizeName(value) {
  return String(value || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/\b(fc|afc|cf|sc|ac|club)\b/g, ' ')
    .replace(/[^a-z0-9]+/g, ' ')
    .trim();
}

function includesTeam(fixture, name) {
  const needle = normalizeName(name);
  if (!needle) return false;
  const participants = Array.isArray(fixture?.participants) ? fixture.participants : [];
  const pool = [
    fixture?.name,
    ...participants.map(p => p?.name),
    ...participants.map(p => p?.short_code)
  ].map(normalizeName).filter(Boolean);
  return pool.some(value => value === needle || value.includes(needle) || needle.includes(value));
}

function matchingFixture(rows, home, away) {
  return (Array.isArray(rows) ? rows : []).find(fixture =>
    includesTeam(fixture, home) && includesTeam(fixture, away)
  ) || null;
}

function coordinatesFrom(fixture) {
  const rows = Array.isArray(fixture?.ballcoordinates) ? fixture.ballcoordinates : [];
  return rows
    .map(point => {
      const x = Number(point?.x);
      const y = Number(point?.y);
      if (!Number.isFinite(x) || !Number.isFinite(y) || x < 0.01 || x > 1.01 || y < -0.02 || y > 1.02) return null;
      return {
        id: String(point.id ?? ''),
        timer: String(point.timer ?? ''),
        x: Math.max(0, Math.min(100, ((x - 0.01) / 1.0) * 100)),
        y: Math.max(0, Math.min(100, ((y + 0.02) / 1.04) * 100))
      };
    })
    .filter(Boolean)
    .sort((a, b) => {
      const na = Number(a.id), nb = Number(b.id);
      return Number.isFinite(na) && Number.isFinite(nb) ? na - nb : a.id.localeCompare(b.id);
    })
    .slice(-120);
}


function isSportmonksInPlay(fixture) {
  const state = fixture?.state || {};
  const label = [
    state.name,
    state.short_name,
    state.developer_name,
    fixture?.state_name
  ].filter(Boolean).join(' ').toLowerCase();
  if (!label) return false;
  if (/(not started|scheduled|full time|finished|cancelled|postponed|abandoned|after penalties|after full time)/i.test(label)) return false;
  return /(in\s*play|in progress|\blive\b|1st half|first half|2nd half|second half|\bht\b|half[ -]?time|extra time|penalt|break time)/i.test(label);
}

function currentParticipantScore(fixture, participant) {
  const scores = (Array.isArray(fixture?.scores) ? fixture.scores : [])
    .filter(row => String(row?.participant_id ?? '') === String(participant?.id ?? ''));
  const current = scores.find(row =>
    /current/i.test(String(row?.description || row?.type?.name || ''))
  ) || scores.find(row => Number(row?.type_id) === 1525) || scores[scores.length - 1];
  const value = current?.score?.goals ?? current?.score?.score ?? current?.score?.current;
  return value == null ? null : String(value);
}

function normalizeSportmonksLiveFixture(fixture) {
  const participants = Array.isArray(fixture?.participants) ? fixture.participants : [];
  const home = participants.find(row => String(row?.meta?.location || '').toLowerCase() === 'home') || participants[0] || null;
  const away = participants.find(row => String(row?.meta?.location || '').toLowerCase() === 'away') || participants.find(row => row !== home) || null;
  const league = fixture?.league || {};
  const state = fixture?.state || {};
  return {
    id: String(fixture?.id ?? ''),
    name: String(fixture?.name || [home?.name, away?.name].filter(Boolean).join(' vs ')),
    starting_at: fixture?.starting_at || null,
    starting_at_timestamp: Number(fixture?.starting_at_timestamp) || null,
    state: String(state?.name || state?.short_name || state?.developer_name || 'In play'),
    state_short: String(state?.short_name || state?.name || 'LIVE'),
    league_id: String(fixture?.league_id ?? league?.id ?? ''),
    league_name: String(league?.name || 'Sportmonks covered league'),
    home: String(home?.name || 'Home'),
    away: String(away?.name || 'Away'),
    home_score: home ? currentParticipantScore(fixture, home) : null,
    away_score: away ? currentParticipantScore(fixture, away) : null
  };
}


function utcDateOffset(baseDate, offsetDays) {
  const value = new Date(baseDate.getTime());
  value.setUTCDate(value.getUTCDate() + offsetDays);
  return value.toISOString().slice(0, 10);
}

function sportmonksKickoffMs(fixture) {
  const timestamp = Number(fixture?.starting_at_timestamp);
  if (Number.isFinite(timestamp) && timestamp > 0) return timestamp * 1000;
  const raw = String(fixture?.starting_at || '').trim();
  if (!raw) return null;
  const parsed = Date.parse(/[zZ]|[+-]\d\d:\d\d$/.test(raw) ? raw : raw.replace(' ', 'T') + 'Z');
  return Number.isFinite(parsed) ? parsed : null;
}

function sportmonksStateText(fixture) {
  const state = fixture?.state || {};
  return String(state?.name || state?.short_name || state?.developer_name || fixture?.state_name || '').trim();
}

function sportmonksIsFinished(fixture) {
  const stateId = String(fixture?.state_id ?? fixture?.state?.id ?? '');
  const label = sportmonksStateText(fixture).toLowerCase();
  return ['5', '7', '8'].includes(stateId) ||
    /(finished|full time|after full time|after extra time|after penalties|ended)/i.test(label);
}

function sportmonksGoal(fixture, participant) {
  if (!participant) return null;
  const value = currentParticipantScore(fixture, participant);
  if (value == null || value === '') return null;
  const goals = Number(value);
  return Number.isFinite(goals) && goals >= 0 ? goals : null;
}

function sportmonksPair(fixture) {
  const participants = Array.isArray(fixture?.participants) ? fixture.participants : [];
  const home = participants.find(row => String(row?.meta?.location || '').toLowerCase() === 'home') || participants[0] || null;
  const away = participants.find(row => String(row?.meta?.location || '').toLowerCase() === 'away') ||
    participants.find(row => row !== home) || null;
  return { home, away };
}

function sportmonksPoisson(k, lambda) {
  let factorial = 1;
  for (let i = 2; i <= k; i += 1) factorial *= i;
  return Math.exp(-lambda) * Math.pow(lambda, k) / factorial;
}

function sportmonksRate(total, count, prior, priorWeight = 4) {
  return (total + prior * priorWeight) / (count + priorWeight);
}

function sportmonksPredictionRows(fixtures, entitledLeagues, now, horizonMs) {
  const byLeague = new Map();
  const global = { matches: 0, homeGoals: 0, awayGoals: 0 };
  const normalized = (Array.isArray(fixtures) ? fixtures : []).map(fixture => {
    const pair = sportmonksPair(fixture);
    const leagueId = String(fixture?.league_id ?? fixture?.league?.id ?? '');
    const league = entitledLeagues.get(leagueId);
    const startMs = sportmonksKickoffMs(fixture);
    return {
      id: String(fixture?.id ?? ''),
      league_id: leagueId,
      league_name: String(fixture?.league?.name || league?.name || 'Covered league'),
      home: String(pair.home?.name || ''),
      away: String(pair.away?.name || ''),
      homeParticipant: pair.home,
      awayParticipant: pair.away,
      starting_at: fixture?.starting_at || null,
      start_ms: startMs,
      state: sportmonksStateText(fixture),
      is_finished: sportmonksIsFinished(fixture),
      home_goals: sportmonksGoal(fixture, pair.home),
      away_goals: sportmonksGoal(fixture, pair.away)
    };
  }).filter(row => row.id && entitledLeagues.has(row.league_id) && row.home && row.away);

  const teamKey = row => row.league_id + '|' + normalizeName(row.name);
  const getLeagueStats = id => {
    if (!byLeague.has(id)) byLeague.set(id, { matches: 0, homeGoals: 0, awayGoals: 0, teams: new Map() });
    return byLeague.get(id);
  };
  const getTeamStats = (stats, name) => {
    const key = normalizeName(name);
    if (!stats.teams.has(key)) {
      stats.teams.set(key, {
        total: 0, homePlayed: 0, homeFor: 0, homeAgainst: 0,
        awayPlayed: 0, awayFor: 0, awayAgainst: 0
      });
    }
    return stats.teams.get(key);
  };

  for (const row of normalized) {
    if (!row.is_finished || row.start_ms == null || row.start_ms > now.getTime() ||
        row.home_goals == null || row.away_goals == null) continue;
    const stats = getLeagueStats(row.league_id);
    stats.matches += 1;
    stats.homeGoals += row.home_goals;
    stats.awayGoals += row.away_goals;
    global.matches += 1;
    global.homeGoals += row.home_goals;
    global.awayGoals += row.away_goals;

    const homeStats = getTeamStats(stats, row.home);
    homeStats.total += 1;
    homeStats.homePlayed += 1;
    homeStats.homeFor += row.home_goals;
    homeStats.homeAgainst += row.away_goals;
    const awayStats = getTeamStats(stats, row.away);
    awayStats.total += 1;
    awayStats.awayPlayed += 1;
    awayStats.awayFor += row.away_goals;
    awayStats.awayAgainst += row.home_goals;
  }

  const fallbackHome = global.matches ? global.homeGoals / global.matches : 1.45;
  const fallbackAway = global.matches ? global.awayGoals / global.matches : 1.15;
  const predictions = [];
  const upcoming = normalized.filter(row =>
    row.start_ms != null && row.start_ms > now.getTime() &&
    row.start_ms <= now.getTime() + horizonMs && !row.is_finished
  );
  const factorial = k => {
    let result = 1;
    for (let i = 2; i <= k; i += 1) result *= i;
    return result;
  };
  const poisson = (k, lambda) => Math.exp(-lambda) * Math.pow(lambda, k) / factorial(k);

  for (const row of upcoming) {
    const stats = getLeagueStats(row.league_id);
    const homeAvg = stats.matches >= 4 ? stats.homeGoals / stats.matches : fallbackHome;
    const awayAvg = stats.matches >= 4 ? stats.awayGoals / stats.matches : fallbackAway;
    const homeStats = stats.teams.get(normalizeName(row.home)) || {
      total: 0, homePlayed: 0, homeFor: 0, homeAgainst: 0, awayPlayed: 0, awayFor: 0, awayAgainst: 0
    };
    const awayStats = stats.teams.get(normalizeName(row.away)) || {
      total: 0, homePlayed: 0, homeFor: 0, homeAgainst: 0, awayPlayed: 0, awayFor: 0, awayAgainst: 0
    };
    const homeScoring = sportmonksRate(homeStats.homeFor, homeStats.homePlayed, homeAvg);
    const homeConceding = sportmonksRate(homeStats.homeAgainst, homeStats.homePlayed, awayAvg);
    const awayScoring = sportmonksRate(awayStats.awayFor, awayStats.awayPlayed, awayAvg);
    const awayConceding = sportmonksRate(awayStats.awayAgainst, awayStats.awayPlayed, homeAvg);
    const lambdaHome = Math.max(0.15, Math.min(4.5, homeScoring * awayConceding / Math.max(0.35, homeAvg)));
    const lambdaAway = Math.max(0.15, Math.min(4.5, awayScoring * homeConceding / Math.max(0.35, awayAvg)));
    let pHome = 0, pDraw = 0, pAway = 0, pOver25 = 0, pBtts = 0, mass = 0;
    for (let h = 0; h <= 9; h += 1) {
      const ph = poisson(h, lambdaHome);
      for (let a = 0; a <= 9; a += 1) {
        const probability = ph * poisson(a, lambdaAway);
        mass += probability;
        if (h > a) pHome += probability;
        else if (h === a) pDraw += probability;
        else pAway += probability;
        if (h + a >= 3) pOver25 += probability;
        if (h > 0 && a > 0) pBtts += probability;
      }
    }
    if (mass > 0) {
      pHome /= mass; pDraw /= mass; pAway /= mass; pOver25 /= mass; pBtts /= mass;
    }
    const probabilities = { home: pHome, draw: pDraw, away: pAway };
    const pick = Object.keys(probabilities).sort((a, b) => probabilities[b] - probabilities[a])[0];
    const homeHistory = homeStats.total || 0;
    const awayHistory = awayStats.total || 0;
    const evidenceStatus = homeHistory >= 4 && awayHistory >= 4 && stats.matches >= 8
      ? 'RECENT_FORM_AVAILABLE_RESEARCH_ONLY'
      : 'EARLY_SAMPLE_RESEARCH_ONLY';
    predictions.push({
      fixture_id: row.id,
      league_id: row.league_id,
      league: row.league_name,
      kickoff: new Date(row.start_ms).toISOString(),
      home: row.home,
      away: row.away,
      expected_goals: { home: lambdaHome, away: lambdaAway, total: lambdaHome + lambdaAway },
      probabilities,
      pick,
      confidence: probabilities[pick],
      markets: {
        over_2_5: pOver25,
        under_2_5: 1 - pOver25,
        both_teams_to_score_yes: pBtts,
        both_teams_to_score_no: 1 - pBtts
      },
      evidence: {
        league_completed_matches_in_window: stats.matches,
        home_team_completed_matches_in_window: homeHistory,
        away_team_completed_matches_in_window: awayHistory,
        home_team_home_matches: homeStats.homePlayed || 0,
        away_team_away_matches: awayStats.awayPlayed || 0,
        history_window_days: 80
      },
      evidence_status: evidenceStatus,
      model: 'SportMonks covered-league recent-form Poisson research v0.1',
      research_only: true,
      betting_qualified: false,
      qualified_for_builder: false,
      bookmaker_odds: null,
      bookmaker_odds_status: 'NO_CURRENT_SPORTYBET_QUOTE_ATTACHED'
    });
  }

  predictions.sort((a, b) => Date.parse(a.kickoff) - Date.parse(b.kickoff));
  return {
    predictions,
    completed_fixtures_in_window: global.matches,
    league_count: entitledLeagues.size,
    covered_leagues: Array.from(entitledLeagues.values()).map(league => ({
      id: league.id,
      name: league.name,
      completed_matches_in_window: (byLeague.get(league.id) || {}).matches || 0
    })).sort((a, b) => a.name.localeCompare(b.name))
  };
}

async function providerGet(url, token) {
  url.searchParams.set('api_token', token);
  const response = await fetch(url.toString(), {
    method: 'GET',
    headers: { Accept: 'application/json' },
    cache: 'no-store'
  });
  if (!response.ok) {
    const status = response.status;
    // Do not return provider response bodies that may contain operational details.
    throw Object.assign(new Error('SPORTMONKS_HTTP_' + status), { status });
  }
  return response.json();
}

export async function onRequestOptions() {
  return new Response(null, { status: 204, headers: JSON_HEADERS });
}

export async function onRequestGet(context) {
  const url = new URL(context.request.url);
  const diagnosticMode = url.searchParams.get('diagnostic') === '1';
  const token = String(context.env?.SPORTMONKS_API_TOKEN || '').trim();
  if (!token) {
    const body = {
      ok: false,
      provider: 'Sportmonks',
      code: 'BALL_TRACKING_PROVIDER_NOT_CONFIGURED',
      message: 'Live ball tracking is not connected. Set the SPORTMONKS_API_TOKEN Cloudflare Pages secret.'
    };
    return json(body, diagnosticMode ? 200 : 503);
  }

  if (url.searchParams.get('mode') === 'account-leagues') {
    try {
      const endpoint = new URL('https://api.sportmonks.com/v3/my/leagues');
      const payload = await providerGet(endpoint, token);
      const leagues = [...new Map((Array.isArray(payload?.data) ? payload.data : [])
        .map(row => ({
          id: String(row?.id ?? ''),
          name: String(row?.name || row?.league?.name || '').trim()
        }))
        .filter(row => row.id && row.name)
        .map(row => [row.id, row])).values()]
        .sort((a, b) => a.name.localeCompare(b.name));
      return json({
        ok: true,
        provider: 'Sportmonks',
        mode: 'account-leagues',
        sampled_at: new Date().toISOString(),
        count: leagues.length,
        leagues
      });
    } catch (error) {
      const status = Number(error?.status) || 502;
      const code = status === 401
        ? 'BALL_TRACKING_PROVIDER_AUTH_FAILED'
        : status === 403
          ? 'BALL_TRACKING_PROVIDER_ACCESS_DENIED'
          : status === 429
            ? 'BALL_TRACKING_PROVIDER_RATE_LIMITED'
            : 'BALL_TRACKING_PROVIDER_UNAVAILABLE';
      const message = status === 401
        ? 'Sportmonks rejected the configured API token. Check the token in Cloudflare Pages.'
        : status === 403
          ? 'Sportmonks denied the account league lookup. Check that the token belongs to an active Football API plan or trial.'
          : status === 429
            ? 'The Sportmonks request limit was reached. Account league monitoring will retry.'
            : 'Sportmonks account league lookup is temporarily unavailable.';
      return json({
        ok: false,
        provider: 'Sportmonks',
        code,
        message,
        ...(diagnosticMode ? { diagnostic: { upstream_status: Number.isFinite(Number(error?.status)) ? Number(error.status) : null } } : {})
      }, diagnosticMode ? 200 : (status === 429 ? 429 : 502));
    }
  }


  if (url.searchParams.get('mode') === 'prediction-board') {
    try {
      const leaguesEndpoint = new URL('https://api.sportmonks.com/v3/my/leagues');
      const leaguesPayload = await providerGet(leaguesEndpoint, token);
      const leagueRows = Array.isArray(leaguesPayload?.data) ? leaguesPayload.data : [];
      const entitledLeagues = new Map();
      for (const row of leagueRows) {
        const id = String(row?.id ?? row?.league_id ?? row?.league?.id ?? '').trim();
        const name = String(row?.name || row?.league?.name || '').trim();
        if (id && name) entitledLeagues.set(id, { id, name });
      }
      if (!entitledLeagues.size) {
        return json({
          ok: true, provider: 'Sportmonks', mode: 'prediction-board',
          sampled_at: new Date().toISOString(), league_count: 0,
          predictions: [], completed_fixtures_in_window: 0, covered_leagues: [],
          message: 'The account returned no league entitlements, so no fixtures were inferred.'
        }, 200, { 'Cache-Control': 'public, max-age=30, s-maxage=90' });
      }
      const now = new Date();
      const startDate = utcDateOffset(now, -80);
      const endDate = utcDateOffset(now, 14);
      const ids = Array.from(entitledLeagues.keys());
      const endpoint = new URL(API_ORIGIN + '/fixtures/between/' + startDate + '/' + endDate);
      endpoint.searchParams.set('include', 'league;participants;state;scores');
      endpoint.searchParams.set('filters', 'fixtureLeagues:' + ids.join(','));
      endpoint.searchParams.set('order', 'desc');
      endpoint.searchParams.set('per_page', '50');
      const allRows = [];
      let pagesRequested = 0;
      let hasMore = false;
      for (let page = 1; page <= 8; page += 1) {
        endpoint.searchParams.set('page', String(page));
        const payload = await providerGet(new URL(endpoint.toString()), token);
        const pageRows = Array.isArray(payload?.data) ? payload.data : [];
        allRows.push(...pageRows);
        pagesRequested = page;
        const pagination = payload?.pagination || payload?.meta?.pagination || {};
        hasMore = pagination.has_more === true || pagination.has_more === 'true' ||
          Boolean(pagination.next_page || pagination.next);
        if (!pageRows.length || (!hasMore && pageRows.length < 50)) {
          hasMore = false;
          break;
        }
        if (pagination.has_more === false && !pagination.next_page && !pagination.next) {
          hasMore = false;
          break;
        }
      }
      const unique = new Map();
      for (const row of allRows) {
        const id = String(row?.id ?? '');
        const leagueId = String(row?.league_id ?? row?.league?.id ?? '');
        if (id && entitledLeagues.has(leagueId)) unique.set(id, row);
      }
      const horizonMs = 14 * 24 * 60 * 60 * 1000;
      const model = sportmonksPredictionRows(Array.from(unique.values()), entitledLeagues, now, horizonMs);
      return json({
        ok: true,
        provider: 'Sportmonks',
        mode: 'prediction-board',
        sampled_at: now.toISOString(),
        window: { history_days: 80, future_days: 14, max_pages: 8, pages_requested: pagesRequested, truncated: hasMore },
        league_count: model.league_count,
        completed_fixtures_in_window: model.completed_fixtures_in_window,
        predicted_fixture_count: model.predictions.length,
        covered_leagues: model.covered_leagues,
        predictions: model.predictions,
        policy: 'Research estimates only. No SportyBet quote is attached; none of these rows can qualify for Odds Builder or Qualified Best.'
      }, 200, { 'Cache-Control': 'public, max-age=45, s-maxage=120, stale-while-revalidate=300' });
    } catch (error) {
      const status = Number(error?.status) || 502;
      const code = status === 401
        ? 'BALL_TRACKING_PROVIDER_AUTH_FAILED'
        : status === 403
          ? 'BALL_TRACKING_PROVIDER_ACCESS_DENIED'
          : status === 429
            ? 'BALL_TRACKING_PROVIDER_RATE_LIMITED'
            : 'BALL_TRACKING_PROVIDER_UNAVAILABLE';
      const message = status === 401
        ? 'Sportmonks rejected the configured API token. Check the token in Cloudflare Pages.'
        : status === 403
          ? 'Sportmonks denied the covered-league fixture lookup. Check the active Football API plan or trial coverage.'
          : status === 429
            ? 'The Sportmonks request limit was reached. Wait for the API quota window to reset before refreshing.'
            : 'Sportmonks could not return covered-league fixtures for the prediction board.';
      return json({
        ok: false, provider: 'Sportmonks', mode: 'prediction-board',
        sampled_at: new Date().toISOString(), code, message,
        ...(diagnosticMode ? { diagnostic: { upstream_status: Number.isFinite(Number(error?.status)) ? Number(error.status) : null } } : {})
      }, diagnosticMode ? 200 : (status === 429 ? 429 : 502), { 'Cache-Control': 'no-store' });
    }
  }

  if (url.searchParams.get('mode') === 'live-fixtures') {
    try {
      // Respect this account's actual league entitlements; never infer coverage from a live-score response alone.
      const leagueAccessEndpoint = new URL('https://api.sportmonks.com/v3/my/leagues');
      const leagueAccessPayload = await providerGet(leagueAccessEndpoint, token);
      const allowedLeagueIds = new Set((Array.isArray(leagueAccessPayload?.data) ? leagueAccessPayload.data : [])
        .map(row => String(row?.id ?? row?.league_id ?? row?.league?.id ?? '').trim())
        .filter(Boolean));

      const endpoint = new URL(API_ORIGIN + '/livescores/inplay');
      endpoint.searchParams.set('include', 'league;participants;scores;state');
      const payload = await providerGet(endpoint, token);
      const rows = Array.isArray(payload?.data) ? payload.data : [];
      const fixtures = rows
        .filter(isSportmonksInPlay)
        .map(normalizeSportmonksLiveFixture)
        .filter(row => row.id && row.home && row.away && allowedLeagueIds.has(String(row.league_id || '')));
      const leagues = [...new Map(fixtures.map(row => [row.league_id || row.league_name, {
        id: row.league_id || null,
        name: row.league_name
      }])).values()];
      return json({
        ok: true,
        provider: 'Sportmonks',
        mode: 'live-fixtures',
        sampled_at: new Date().toISOString(),
        count: fixtures.length,
        leagues,
        fixtures
      });
    } catch (error) {
      const status = Number(error?.status) || 502;
      const code = status === 401
        ? 'BALL_TRACKING_PROVIDER_AUTH_FAILED'
        : status === 403
          ? 'BALL_TRACKING_PROVIDER_ACCESS_DENIED'
          : status === 429
            ? 'BALL_TRACKING_PROVIDER_RATE_LIMITED'
            : 'BALL_TRACKING_PROVIDER_UNAVAILABLE';
      const message = status === 401
        ? 'Sportmonks rejected the configured API token. Check the token in Cloudflare Pages.'
        : status === 403
          ? 'Sportmonks recognized the token but denied this livescore request. Check account plan and league access in MySportmonks.'
          : status === 429
            ? 'The Sportmonks request limit was reached. Live league discovery will retry.'
            : 'Sportmonks live league discovery is temporarily unavailable.';
      return json({
        ok: false,
        provider: 'Sportmonks',
        code,
        message,
        ...(diagnosticMode ? { diagnostic: { upstream_status: Number.isFinite(Number(error?.status)) ? Number(error.status) : null } } : {})
      }, diagnosticMode ? 200 : (status === 429 ? 429 : 502));
    }
  }

  const fixtureId = String(url.searchParams.get('fixture_id') || '').trim();
  const eventId = String(url.searchParams.get('event_id') || '').trim();
  const home = String(url.searchParams.get('home') || '').trim();
  const away = String(url.searchParams.get('away') || '').trim();
  const dateParam = String(url.searchParams.get('date') || '').trim();

  if (!fixtureId && (!eventId || !home || !away)) {
    return json({ ok: false, code: 'MATCH_IDENTITY_REQUIRED', message: 'A live match and both team names are required to resolve the tracking feed.' }, 400);
  }
  if (fixtureId && !/^\d{1,12}$/.test(fixtureId)) {
    return json({ ok: false, code: 'INVALID_FIXTURE_ID', message: 'The tracking fixture ID is invalid.' }, 400);
  }
  if (!fixtureId && dateParam && !/^\d{4}-\d{2}-\d{2}$/.test(dateParam)) {
    return json({ ok: false, code: 'INVALID_DATE', message: 'The match date must use YYYY-MM-DD.' }, 400);
  }

  try {
    let fixture = null;
    if (fixtureId) {
      const endpoint = new URL(API_ORIGIN + '/fixtures/' + fixtureId);
      endpoint.searchParams.set('include', 'ballCoordinates;participants');
      const payload = await providerGet(endpoint, token);
      fixture = payload?.data || null;
      if (!fixture) return json({ ok: false, code: 'TRACKING_FIXTURE_NOT_FOUND', message: 'The tracking provider no longer returns this fixture.' }, 404);
    } else {
      const endpoint = new URL(API_ORIGIN + '/livescores');
      endpoint.searchParams.set('include', 'participants;ballCoordinates');
      const payload = await providerGet(endpoint, token);
      const rows = Array.isArray(payload?.data) ? payload.data : [];
      fixture = matchingFixture(rows, home, away);
      if (!fixture) {
        return json({
          ok: false,
          provider: 'Sportmonks',
          code: 'LIVE_TRACKING_FIXTURE_NOT_FOUND',
          message: 'The ball-tracking provider did not return this match among its live fixtures.',
          event_id: eventId
        }, 404);
      }
    }

    const coordinates = coordinatesFrom(fixture);
    if (!coordinates.length) {
      return json({
        ok: false,
        provider: 'Sportmonks',
        code: 'BALL_COORDINATES_UNAVAILABLE',
        fixture_id: String(fixture.id),
        fixture_name: fixture.name || null,
        message: 'The provider matched this fixture but has not supplied ball-coordinate samples for it. The pitch marker is intentionally hidden.'
      }, 200);
    }

    const latest = coordinates[coordinates.length - 1];
    return json({
      ok: true,
      provider: 'Sportmonks',
      fixture_id: String(fixture.id),
      fixture_name: fixture.name || null,
      sample_count: coordinates.length,
      coordinates: coordinates.slice(-40),
      latest,
      provider_match_time: latest.timer || null,
      sampled_at: new Date().toISOString()
    });
  } catch (error) {
    const status = Number(error?.status) || 502;
    const code = status === 401
      ? 'BALL_TRACKING_PROVIDER_AUTH_FAILED'
      : status === 403
        ? 'BALL_TRACKING_PROVIDER_ACCESS_DENIED'
        : status === 429
          ? 'BALL_TRACKING_PROVIDER_RATE_LIMITED'
          : 'BALL_TRACKING_PROVIDER_UNAVAILABLE';
    const message = status === 401
      ? 'Sportmonks rejected the configured API token. Check the token in Cloudflare Pages.'
      : status === 403
        ? 'Sportmonks recognized the request but denied access to the requested resource. Check selected league coverage and ballCoordinates access in MySportmonks.'
        : status === 429
          ? 'The ball-tracking provider rate limit was reached. Tracking will retry.'
          : 'The live ball-tracking provider is temporarily unavailable.';
    const body = {
      ok: false,
      provider: 'Sportmonks',
      code,
      message,
      ...(diagnosticMode ? { diagnostic: { upstream_status: Number.isFinite(Number(error?.status)) ? Number(error.status) : null } } : {})
    };
    return json(body, diagnosticMode ? 200 : (status === 429 ? 429 : 502));
  }
}
