const API_ORIGIN = 'https://api.sportmonks.com/v3/football';
const JSON_HEADERS = {
  'Content-Type': 'application/json; charset=utf-8',
  'Cache-Control': 'no-store',
  'Access-Control-Allow-Origin': '*',
  'Access-Control-Allow-Methods': 'GET, OPTIONS',
  'Access-Control-Allow-Headers': 'Content-Type'
};

function json(body, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: JSON_HEADERS });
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
