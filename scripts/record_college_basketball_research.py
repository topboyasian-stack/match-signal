#!/usr/bin/env python3
"""Collect durable research-only NCAA basketball scores, live observations and SportyBet quotes.

This is a data-capture job, not a betting or prediction-promotion job. NCAAM and
NCAAW are kept as separate competition labels; source gaps are recorded rather
than silently treated as zero results.
"""
import copy
import gzip
import hashlib
import json
import re
import time
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OBS_DIR = DATA / "college_basketball_observation_shards"
MARKET_DIR = DATA / "college_basketball_market_shards"
CURRENT_NCAAM = DATA / "ncaam_live_current.json"
CURRENT_NCAAW = DATA / "ncaaw_live_current.json"
STATUS_PATH = DATA / "college_basketball_research_status.json"
SPORTYBET_URL = "https://match-signal.pages.dev/api/sportybet-basketball"
SHARD_COUNT = 16
BACKFILL_DAYS = 45
BACKFILL_DAYS_PER_RUN = 2
SNAPSHOT_RETENTION_DAYS = 60
MARKET_POLL_MINUTES = 12
SUMMARY_TIMEOUT = 12
COMPETITIONS = {
    "NCAAM": {
        "label": "NCAA Men's College Basketball",
        "base": "https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball",
    },
    "NCAAW": {
        "label": "NCAA Women's College Basketball",
        "base": "https://site.api.espn.com/apis/site/v2/sports/basketball/womens-college-basketball",
    },
}
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "MatchSignalResearch/1.0 (public sports data; paper-only)"})
OBS_PREFIX = "college_basketball_observations"
MARKET_PREFIX = "college_basketball_markets"


def utc_now():
    return datetime.now(timezone.utc)


def iso(value=None):
    return (value or utc_now()).astimezone(timezone.utc).isoformat()


def get_json(url, params=None, timeout=SUMMARY_TIMEOUT):
    response = SESSION.get(url, params=params, timeout=timeout)
    response.raise_for_status()
    return response.json()


def safe_number(value):
    try:
        if value is None or str(value).strip() == "":
            return None
        number = float(value)
        return number if number == number and abs(number) != float("inf") else None
    except (TypeError, ValueError):
        return None


def state_of(event):
    status = event.get("status") or {}
    kind = status.get("type") or {}
    text = " ".join(str(status.get(k) or "") for k in ("name", "description", "shortDetail")).lower()
    if kind.get("completed") or re.search(r"\b(final|final/ot|ended|complete|completed)\b", text):
        return "final"
    if kind.get("state") == "in" or re.search(r"\b(live|in progress|halftime|half time|quarter|overtime)\b", text):
        return "live"
    return "scheduled"


def normalize_event(event, competition, observed_at):
    contests = event.get("competitions") or []
    contest = contests[0] if contests else {}
    competitors = contest.get("competitors") or []
    home = next((row for row in competitors if row.get("homeAway") == "home"), competitors[0] if competitors else {})
    away = next((row for row in competitors if row.get("homeAway") == "away"), competitors[1] if len(competitors) > 1 else {})
    home_team = home.get("team") or {}
    away_team = away.get("team") or {}
    status = event.get("status") or {}
    kind = status.get("type") or {}
    return {
        "event_id": str(event.get("id") or ""),
        "competition": competition,
        "competition_label": COMPETITIONS[competition]["label"],
        "scheduled_at": event.get("date") or contest.get("date"),
        "game_state": state_of(event),
        "status": kind.get("shortDetail") or kind.get("description") or kind.get("name") or "Scheduled",
        "period": status.get("period"),
        "clock": status.get("displayClock") or status.get("clock"),
        "home": {
            "id": str(home_team.get("id") or home.get("id") or ""),
            "name": home_team.get("displayName") or home_team.get("name") or home.get("displayName") or "",
            "score": safe_number(home.get("score")),
            "winner": home.get("winner"),
        },
        "away": {
            "id": str(away_team.get("id") or away.get("id") or ""),
            "name": away_team.get("displayName") or away_team.get("name") or away.get("displayName") or "",
            "score": safe_number(away.get("score")),
            "winner": away.get("winner"),
        },
        "neutral_site": contest.get("neutralSite"),
        "source": "ESPN public scoreboard",
        "observed_at": iso(observed_at),
    }


def scoreboard_day(competition, day):
    base = COMPETITIONS[competition]["base"]
    payload = get_json(base + "/scoreboard", {"dates": day, "limit": 1000})
    events = payload.get("events") or []
    if not isinstance(events, list):
        raise RuntimeError("ESPN scoreboard response omitted its events array")
    return events


def current_window_dates(now):
    eastern_day = now.astimezone(ZoneInfo("America/New_York")).date()
    return [(eastern_day + timedelta(days=offset)).strftime("%Y%m%d") for offset in (-1, 0, 1)]


def backfill_dates(now):
    eastern_day = now.astimezone(ZoneInfo("America/New_York")).date()
    return [(eastern_day - timedelta(days=offset)).strftime("%Y%m%d") for offset in range(BACKFILL_DAYS, 0, -1)]


def read_collection(directory, prefix, collection_key):
    metadata = {}
    rows = {}
    files = sorted(directory.glob(prefix + "_*.json.gz")) if directory.exists() else []
    for path in files:
        try:
            with gzip.open(path, "rt", encoding="utf-8") as source:
                payload = json.load(source)
        except (OSError, EOFError, json.JSONDecodeError) as exc:
            raise RuntimeError("Invalid compressed research shard " + path.name) from exc
        for key, value in payload.items():
            if key != collection_key:
                metadata[key] = value
        for key, value in (payload.get(collection_key) or {}).items():
            if key not in rows:
                rows[key] = value
                continue
            existing = rows[key]
            incoming = value
            snapshot_key = "snapshots"
            snapshots = list(existing.get(snapshot_key) or [])
            known = {str(item.get("observed_at") or item.get("captured_at") or "") for item in snapshots}
            for item in incoming.get(snapshot_key) or []:
                signature = str(item.get("observed_at") or item.get("captured_at") or "")
                if signature and signature not in known:
                    snapshots.append(item)
                    known.add(signature)
            snapshots.sort(key=lambda item: str(item.get("observed_at") or item.get("captured_at") or ""))
            existing[snapshot_key] = snapshots
            if incoming.get("result"):
                existing["result"] = incoming["result"]
            if incoming.get("latest"):
                old_at = str((existing.get("latest") or {}).get("observed_at") or (existing.get("latest") or {}).get("captured_at") or "")
                new_at = str((incoming.get("latest") or {}).get("observed_at") or (incoming.get("latest") or {}).get("captured_at") or "")
                if new_at >= old_at:
                    existing["latest"] = incoming["latest"]
            for field in ("scheduled_at", "home", "away", "competition", "tournament", "tournament_id", "source"):
                if incoming.get(field) and not existing.get(field):
                    existing[field] = incoming[field]
    return {**metadata, collection_key: rows}


def write_collection(payload, directory, prefix, collection_key):
    directory.mkdir(parents=True, exist_ok=True)
    buckets = [{} for _ in range(SHARD_COUNT)]
    for event_id, row in (payload.get(collection_key) or {}).items():
        index = int(hashlib.sha256(str(event_id).encode("utf-8")).hexdigest()[:8], 16) % SHARD_COUNT
        buckets[index][str(event_id)] = row
    metadata = {key: value for key, value in payload.items() if key != collection_key}
    wanted = set()
    for index, rows in enumerate(buckets):
        if not rows and index != 0:
            continue
        filename = prefix + "_" + str(index).zfill(2) + ".json.gz"
        path = directory / filename
        temporary = path.with_name(path.name + ".tmp")
        body = dict(metadata)
        body[collection_key] = rows
        compressed = gzip.compress((json.dumps(body, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"), compresslevel=6, mtime=0)
        if path.exists() and path.read_bytes() == compressed:
            wanted.add(filename)
            continue
        temporary.write_bytes(compressed)
        temporary.replace(path)
        wanted.add(filename)
    for old in directory.glob(prefix + "_*.json.gz"):
        if old.name not in wanted:
            old.unlink()


def game_key(event):
    return str(event.get("competition") or "") + ":" + str(event.get("event_id") or "")


def final_result(row, observed_at):
    home_score = row.get("home", {}).get("score")
    away_score = row.get("away", {}).get("score")
    if row.get("home", {}).get("winner") is True:
        winner = row.get("home", {}).get("name")
    elif row.get("away", {}).get("winner") is True:
        winner = row.get("away", {}).get("name")
    elif home_score is not None and away_score is not None and home_score != away_score:
        winner = row.get("home", {}).get("name") if home_score > away_score else row.get("away", {}).get("name")
    else:
        winner = None
    return {
        "settled": home_score is not None and away_score is not None,
        "first_observed_final_at": iso(observed_at),
        "event_id": row.get("event_id"),
        "competition": row.get("competition"),
        "scheduled_at": row.get("scheduled_at"),
        "home": row.get("home", {}).get("name"),
        "away": row.get("away", {}).get("name"),
        "home_score": home_score,
        "away_score": away_score,
        "winner": winner,
        "source": "ESPN public scoreboard",
    }


def should_append(previous, current):
    if not previous:
        return True
    if previous.get("game_state") != current.get("game_state"):
        return True
    for field in ("status", "period", "clock"):
        if previous.get(field) != current.get(field):
            return True
    for side in ("home", "away"):
        old = previous.get(side) or {}
        new = current.get(side) or {}
        if old.get("score") != new.get("score") or old.get("winner") != new.get("winner"):
            return True
    old_at = str(previous.get("observed_at") or "")
    new_at = str(current.get("observed_at") or "")
    if current.get("game_state") == "live":
        try:
            old_time = datetime.fromisoformat(old_at.replace("Z", "+00:00"))
            new_time = datetime.fromisoformat(new_at.replace("Z", "+00:00"))
            return (new_time - old_time).total_seconds() >= 240
        except ValueError:
            return True
    return current.get("game_state") == "final" and not previous.get("game_state") == "final"


def merge_event_into_history(history, snapshot, detailed_summary=None):
    key = game_key(snapshot)
    games = history.setdefault("games", {})
    existing = games.setdefault(key, {
        "event_id": snapshot.get("event_id"),
        "competition": snapshot.get("competition"),
        "scheduled_at": snapshot.get("scheduled_at"),
        "home": snapshot.get("home", {}).get("name"),
        "away": snapshot.get("away", {}).get("name"),
        "first_seen_at": snapshot.get("observed_at"),
        "snapshots": [],
        "result": None,
        "latest": None,
    })
    existing["scheduled_at"] = snapshot.get("scheduled_at") or existing.get("scheduled_at")
    existing["home"] = snapshot.get("home", {}).get("name") or existing.get("home")
    existing["away"] = snapshot.get("away", {}).get("name") or existing.get("away")
    previous = existing.get("latest")
    row = dict(snapshot)
    if detailed_summary:
        row["summary"] = detailed_summary
    append_snapshot = snapshot.get("game_state") in ("live", "final") and should_append(previous, row)
    if append_snapshot:
        existing.setdefault("snapshots", []).append(row)
        existing["latest"] = row
    elif previous is None and snapshot.get("game_state") in ("live", "final"):
        existing["latest"] = row
    if snapshot.get("game_state") == "final":
        new_score = {
            "home": snapshot.get("home", {}).get("score"),
            "away": snapshot.get("away", {}).get("score"),
        }
        if new_score["home"] is not None and new_score["away"] is not None:
            if not existing.get("result") or existing.get("final_score") != new_score:
                existing["result"] = final_result(snapshot, snapshot.get("observed_at"))
                existing["final_score"] = new_score
    return key


def normalize_summary(payload):
    plays = payload.get("plays") or (payload.get("playByPlay") or {}).get("plays") or []
    recent_plays = []
    for play in plays[-25:]:
        period = play.get("period") or {}
        clock = play.get("clock") or {}
        play_type = play.get("type") or {}
        team = play.get("team") or {}
        recent_plays.append({
            "period": period.get("number") if isinstance(period, dict) else period,
            "clock": clock.get("displayValue") if isinstance(clock, dict) else clock,
            "text": play.get("text") or play.get("shortText"),
            "type": play_type.get("text") if isinstance(play_type, dict) else play_type,
            "team": team.get("displayName") or team.get("name") if isinstance(team, dict) else team,
            "home_score": play.get("homeScore"),
            "away_score": play.get("awayScore"),
        })
    box = payload.get("boxscore") or {}
    return {
        "plays_available": bool(plays),
        "boxscore_available": bool(box.get("teams") or box.get("players")),
        "recent_plays": recent_plays,
        "team_statistics": box.get("teams") or [],
        "player_statistics": box.get("players") or [],
        "summary_source": "ESPN public event summary",
    }


def collect_competition_scores(competition, now, history, status):
    base = COMPETITIONS[competition]["base"]
    window = current_window_dates(now)
    history_dates = backfill_dates(now)
    already_checked = set((history.get("backfill_checked_dates") or {}).get(competition) or [])
    backfill_cursor = int((history.get("backfill_cursor") or {}).get(competition) or 0)
    event_map = {}
    scoreboard_errors = []
    successful_days = set()
    current_events = {}
    for day in window:
        try:
            events = scoreboard_day(competition, day)
            successful_days.add(day)
            for event in events:
                event_id = str(event.get("id") or "")
                if event_id:
                    event_map[event_id] = event
                    current_events[event_id] = event
        except Exception as exc:
            scoreboard_errors.append({"competition": competition, "date": day, "error": str(exc)[:240]})
    missing = [day for day in history_dates if day not in already_checked and day not in window]
    if missing:
        start = backfill_cursor % len(missing)
        rotated = missing[start:] + missing[:start]
        batch = rotated[:BACKFILL_DAYS_PER_RUN]
        for day in batch:
            try:
                for event in scoreboard_day(competition, day):
                    event_id = str(event.get("id") or "")
                    if event_id:
                        event_map[event_id] = event
                successful_days.add(day)
            except Exception as exc:
                scoreboard_errors.append({"competition": competition, "date": day, "backfill": True, "error": str(exc)[:240]})
            time.sleep(0.12)
        cursor_map = history.setdefault("backfill_cursor", {})
        cursor_map[competition] = (start + len(batch)) % max(1, len(missing))
    if successful_days:
        checked = history.setdefault("backfill_checked_dates", {})
        checked[competition] = sorted(set(checked.get(competition) or []) | successful_days)
    checked_now = set(history.get("backfill_checked_dates", {}).get(competition) or [])
    complete = all(day in checked_now for day in history_dates)
    status["scoreboard"][competition] = {
        "source": "ESPN public scoreboard",
        "window_dates_checked": window,
        "historical_backfill_days_target": BACKFILL_DAYS,
        "historical_backfill_days_checked": sum(1 for day in history_dates if day in checked_now),
        "historical_backfill_complete": complete,
        "scoreboard_errors": scoreboard_errors,
        "events_returned_this_run": len(event_map),
    }
    live_events = []
    current_rows = []
    summaries_added = 0
    for event_id, raw in event_map.items():
        row = normalize_event(raw, competition, now)
        is_current_window = event_id in current_events
        if row["game_state"] == "scheduled":
            if is_current_window:
                row.pop("observed_at", None)
                current_rows.append(row)
            continue
        key = game_key(row)
        existing = history.get("games", {}).get(key) or {}
        previous_state = (existing.get("latest") or {}).get("game_state")
        needs_summary = row["game_state"] == "live" or (row["game_state"] == "final" and previous_state == "live")
        summary = None
        if needs_summary:
            try:
                payload = get_json(base + "/summary", {"event": event_id})
                summary = normalize_summary(payload)
                summaries_added += 1
            except Exception as exc:
                row["summary_error"] = str(exc)[:200]
        merge_event_into_history(history, row, summary)
        if row["game_state"] == "live" and is_current_window:
            live_events.append(row)
        if is_current_window:
            if row["game_state"] != "live":
                row.pop("observed_at", None)
            current_rows.append(row)
    history["backfill_complete"] = all(
        all(day in set(history.get("backfill_checked_dates", {}).get(code) or []) for day in history_dates)
        for code in COMPETITIONS
    )
    status["scoreboard"][competition]["live_events_now"] = len(live_events)
    status["scoreboard"][competition]["settled_results_in_archive"] = sum(
        1 for row in history.get("games", {}).values()
        if row.get("competition") == competition and row.get("result", {}).get("settled") is True
    )
    status["scoreboard"][competition]["summaries_requested_this_run"] = summaries_added
    return {
        "competition": competition,
        "checked_at": iso(now),
        "source": "ESPN public scoreboard/event summary",
        "mode": "PAPER_RESEARCH_ONLY",
        "live_count": len(live_events),
        "events": sorted(current_rows, key=lambda row: str(row.get("scheduled_at") or "")),
        "live_events": live_events,
    }


def normalized_team(value):
    text = re.sub(r"[^a-z0-9 ]", " ", str(value or "").lower())
    aliases = {"uconn": "connecticut", "unc": "north carolina"}
    tokens = [aliases.get(token, token) for token in text.split()]
    ignored = {"university", "college", "the", "of", "at", "team"}
    tokens = [token for token in tokens if token not in ignored]
    return " ".join(tokens)


def team_similarity(left, right):
    a = normalized_team(left)
    b = normalized_team(right)
    if not a or not b:
        return 0.0
    if a == b or a in b or b in a:
        return 1.0
    a_set, b_set = set(a.split()), set(b.split())
    overlap = len(a_set & b_set) / max(1, len(a_set | b_set))
    return max(overlap, SequenceMatcher(None, a, b).ratio())


def identify_competition(event, current_scoreboards):
    tournament = str(event.get("tournament") or "").lower()
    if re.search(r"\b(ncaaw|women|womens|women's|female|wbb|ncaa w)\b", tournament):
        return "NCAAW"
    start = safe_number(event.get("start_time_ms"))
    if start is None:
        try:
            start = datetime.fromisoformat(str(event.get("start_time") or "").replace("Z", "+00:00")).timestamp() * 1000
        except ValueError:
            return None
    candidates = []
    for competition, rows in current_scoreboards.items():
        for row in rows:
            try:
                row_start = datetime.fromisoformat(str(row.get("scheduled_at") or "").replace("Z", "+00:00")).timestamp() * 1000
            except ValueError:
                continue
            if abs(row_start - start) > 8 * 60 * 60 * 1000:
                continue
            same = (
                team_similarity(event.get("home"), row.get("home", {}).get("name")) >= 0.62
                and team_similarity(event.get("away"), row.get("away", {}).get("name")) >= 0.62
            )
            reverse = (
                team_similarity(event.get("home"), row.get("away", {}).get("name")) >= 0.62
                and team_similarity(event.get("away"), row.get("home", {}).get("name")) >= 0.62
            )
            if same or reverse:
                candidates.append((competition, max(
                    team_similarity(event.get("home"), row.get("home", {}).get("name")),
                    team_similarity(event.get("home"), row.get("away", {}).get("name")),
                ) + max(
                    team_similarity(event.get("away"), row.get("away", {}).get("name")),
                    team_similarity(event.get("away"), row.get("home", {}).get("name")),
                )))
    if len(candidates) == 1:
        return candidates[0][0]
    if len(candidates) > 1:
        candidates.sort(key=lambda item: item[1], reverse=True)
        if candidates[0][1] - candidates[1][1] >= 0.2:
            return candidates[0][0]
    if re.search(r"\b(ncaam|ncaab|men|mens|men's|male)\b", tournament):
        return "NCAAM"
    if re.search(r"\b(ncaa|college)\b", tournament):
        # Generic labels are only used as a last-resort men's classification if
        # no unique scoreboard identity matched. Women-labelled feeds are handled above.
        return "NCAAM"
    return None


def normalize_market_event(event):
    raw_markets = event.get("markets") or []
    markets = []
    for market in raw_markets:
        market_id = str(market.get("id") or "")
        if not market_id:
            continue
        outcomes = []
        for outcome in market.get("outcomes") or []:
            odds = safe_number(outcome.get("odds"))
            if odds is None or odds <= 1 or outcome.get("active") is False:
                continue
            outcomes.append({
                "id": str(outcome.get("id") or ""),
                "name": str(outcome.get("name") or ""),
                "odds": odds,
                "active": outcome.get("active", True),
            })
        markets.append({
            "market_id": market_id,
            "market_name": str(market.get("name") or ""),
            "specifier": str(market.get("specifier") or ""),
            "status": str(market.get("status") or ""),
            "outcomes": outcomes,
        })
    return markets


def capture_sportybet_markets(now, current_scoreboards, archive):
    last_attempt = str(archive.get("last_capture_attempt_at") or "")
    try:
        last_dt = datetime.fromisoformat(last_attempt.replace("Z", "+00:00"))
    except ValueError:
        last_dt = None
    if last_dt and (now - last_dt).total_seconds() < MARKET_POLL_MINUTES * 60:
        existing_rows = archive.get("market_events") or {}
        return {
            "attempted": False, "reason": "CAPTURE_CADENCE_GUARD",
            "unique_events": len(existing_rows),
            "snapshots_added": 0, "errors": [],
        }
    errors = []
    candidate_events = {}
    pages_read = 0
    stale_source = False
    for page in range(1, 7):
        try:
            payload = get_json(SPORTYBET_URL, {
                "all": "true", "pageSize": 100, "timeline": 168, "pageNum": page,
            }, timeout=25)
            pages_read += 1
            if payload.get("ok") is not True:
                raise RuntimeError(str(payload.get("error") or "SportyBet response was not ok"))
            if payload.get("stale") is True or payload.get("quote_freshness") == "STALE_FALLBACK":
                stale_source = True
                errors.append("SportyBet returned a stale fallback; those prices were not recorded as fresh observations.")
                break
            for event in payload.get("events") or []:
                if event.get("feed_stale") is True:
                    continue
                competition = identify_competition(event, current_scoreboards)
                if competition not in COMPETITIONS:
                    continue
                event_id = str(event.get("event_id") or "")
                if not event_id:
                    continue
                event["competition"] = competition
                candidate_events[event_id] = event
            if payload.get("catalogue_page_has_more") is not True:
                break
            time.sleep(0.15)
        except Exception as exc:
            errors.append("page " + str(page) + ": " + str(exc)[:220])
            if page == 1:
                break
    snapshots_added = 0
    if not stale_source:
        rows = archive.setdefault("market_events", {})
        for event_id, event in candidate_events.items():
            markets = normalize_market_event(event)
            if not markets:
                continue
            start_time = event.get("start_time")
            event_row = rows.setdefault(event_id, {
                "event_id": event_id,
                "competition": event.get("competition"),
                "home": event.get("home"),
                "away": event.get("away"),
                "tournament": event.get("tournament"),
                "tournament_id": event.get("tournament_id"),
                "start_time": start_time,
                "source": "SportyBet Nigeria via Match Signal public proxy",
                "snapshots": [],
                "latest": None,
            })
            event_row["competition"] = event.get("competition") or event_row.get("competition")
            event_row["home"] = event.get("home") or event_row.get("home")
            event_row["away"] = event.get("away") or event_row.get("away")
            event_row["tournament"] = event.get("tournament") or event_row.get("tournament")
            event_row["tournament_id"] = event.get("tournament_id") or event_row.get("tournament_id")
            event_row["start_time"] = start_time or event_row.get("start_time")
            source_time = str(event.get("fetched_at") or "")
            try:
                starts_at = datetime.fromisoformat(str(start_time or "").replace("Z", "+00:00"))
                phase = "pregame" if starts_at > now else "in_play_or_started"
            except ValueError:
                phase = "unknown_start_time"
            snapshot = {
                "captured_at": iso(now),
                "source_quote_observed_at": source_time or None,
                "phase": phase,
                "pre_match_only": phase == "pregame",
                "markets": markets,
                "source": "SportyBet Nigeria via Match Signal public proxy",
                "quote_timestamp_semantics": "feed fetched_at; not represented as official bookmaker close",
            }
            previous = event_row.get("latest") or {}
            last_snapshot_at = str(previous.get("captured_at") or "")
            same_markets = previous.get("markets") == markets
            try:
                age = (now - datetime.fromisoformat(last_snapshot_at.replace("Z", "+00:00"))).total_seconds()
            except ValueError:
                age = float("inf")
            if not same_markets or age >= MARKET_POLL_MINUTES * 60:
                event_row.setdefault("snapshots", []).append(snapshot)
                event_row["latest"] = snapshot
                snapshots_added += 1
        archive["market_events"] = rows
    archive["last_capture_attempt_at"] = iso(now)
    archive["last_capture_error"] = errors[-1] if errors else None
    archive["last_capture_source_stale"] = stale_source
    return {
        "attempted": True,
        "pages_read": pages_read,
        "eligible_ncaam_ncaaw_events": len(candidate_events),
        "unique_events": len(archive.get("market_events") or {}),
        "snapshots_added": snapshots_added,
        "source_stale": stale_source,
        "errors": errors,
    }


def prune_history(history, market_archive, now):
    cutoff = now - timedelta(days=SNAPSHOT_RETENTION_DAYS)
    for key, game in (history.get("games") or {}).items():
        snapshots = game.get("snapshots") or []
        retained = []
        final_rows = [row for row in snapshots if row.get("game_state") == "final"]
        for row in snapshots:
            try:
                stamp = datetime.fromisoformat(str(row.get("observed_at") or "").replace("Z", "+00:00"))
            except ValueError:
                continue
            if stamp >= cutoff and row.get("game_state") != "final":
                retained.append(row)
        if final_rows:
            retained.append(final_rows[-1])
        seen = set()
        game["snapshots"] = [
            row for row in sorted(retained, key=lambda row: str(row.get("observed_at") or ""))
            if str(row.get("observed_at") or "") not in seen and not seen.add(str(row.get("observed_at") or ""))
        ]
    # Keep market quote snapshots permanently: old pre-match lines are required
    # for later settled-market, closing-line and walk-forward research. Live-game
    # score/clock snapshots are bounded above, but immutable market evidence is not.


def archive_market_rows(history):
    return history.get("market_events") or {}


def write_json_if_changed(path, payload, compare_ignoring_checked_at=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        try:
            previous = json.loads(path.read_text(encoding="utf-8"))
            current_for_compare = dict(payload)
            previous_for_compare = dict(previous)
            if compare_ignoring_checked_at:
                current_for_compare.pop("checked_at", None)
                previous_for_compare.pop("checked_at", None)
            if current_for_compare == previous_for_compare:
                return False
        except (OSError, json.JSONDecodeError):
            pass
    encoded = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(encoded, encoding="utf-8")
    temporary.replace(path)
    return True


def main():
    now = utc_now()
    history = read_collection(OBS_DIR, OBS_PREFIX, "games")
    history_before = copy.deepcopy(history)
    history.setdefault("games", {})
    history.setdefault("backfill_checked_dates", {})
    history.setdefault("backfill_cursor", {})
    market_archive = read_collection(MARKET_DIR, MARKET_PREFIX, "market_events")
    market_before = copy.deepcopy(market_archive)
    market_archive.setdefault("market_events", {})
    status = {
        "schema_version": "college-basketball-research-capture-v1",
        "mode": "PAPER_RESEARCH_ONLY",
        "checked_at": iso(now),
        "sources": {
            "scores_and_results": "ESPN public scoreboard",
            "live_context": "ESPN public event summary",
            "bookmaker_quotes": "SportyBet Nigeria through Match Signal public proxy",
        },
        "policy": {
            "market_prices_are_not_model_probabilities": True,
            "no_betting_or_auto_promotion": True,
            "keep_ncaam_and_ncaaw_separate": True,
            "freshness": "Capture time and provider feed timestamp are retained separately.",
        },
        "scoreboard": {},
    }
    current_scoreboards = {}
    for competition in COMPETITIONS:
        current = collect_competition_scores(competition, now, history, status)
        current_scoreboards[competition] = current["events"]
        path = CURRENT_NCAAM if competition == "NCAAM" else CURRENT_NCAAW
        write_json_if_changed(path, current, compare_ignoring_checked_at=True)
    market_status = capture_sportybet_markets(now, current_scoreboards, market_archive)
    status["market_capture"] = market_status
    status["unique_external_settled_results"] = sum(
        1 for row in history.get("games", {}).values()
        if row.get("result", {}).get("settled") is True
    )
    status["unique_observed_games"] = len(history.get("games") or {})
    status["market_events_archived"] = len(market_archive.get("market_events") or {})
    status["last_market_capture_attempt_at"] = market_archive.get("last_capture_attempt_at")
    status["backfill"] = {
        "days_target": BACKFILL_DAYS,
        "checked_dates_by_competition": history.get("backfill_checked_dates") or {},
        "complete": bool(history.get("backfill_complete")),
    }
    # Avoid adding a status-only commit every five minutes when the feeds are quiet.
    old_status = {}
    if STATUS_PATH.exists():
        try:
            old_status = json.loads(STATUS_PATH.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            old_status = {}
    previous_checked = old_status.get("checked_at")
    try:
        previous_time = datetime.fromisoformat(str(previous_checked).replace("Z", "+00:00"))
    except ValueError:
        previous_time = now - timedelta(hours=1)
    report_signature = json.dumps({k: v for k, v in status.items() if k != "checked_at"}, sort_keys=True)
    old_signature = json.dumps({k: v for k, v in old_status.items() if k != "checked_at"}, sort_keys=True)
    if report_signature != old_signature or (now - previous_time).total_seconds() >= 1800:
        write_json_if_changed(STATUS_PATH, status)
    prune_history(history, market_archive, now)
    history_changed = any(history.get(key) != value for key, value in history_before.items()) or any(key not in history_before for key in history)
    market_changed = any(market_archive.get(key) != value for key, value in market_before.items()) or any(key not in market_before for key in market_archive)
    if history_changed or not history.get("updated_at"):
        history["updated_at"] = iso(now)
    history["source"] = "ESPN public scoreboard/event summary"
    history["mode"] = "PAPER_RESEARCH_ONLY"
    if market_changed or not market_archive.get("updated_at"):
        market_archive["updated_at"] = iso(now)
    market_archive["source"] = "SportyBet Nigeria via Match Signal public proxy"
    market_archive["mode"] = "PAPER_RESEARCH_ONLY"
    write_collection(history, OBS_DIR, OBS_PREFIX, "games")
    write_collection(market_archive, MARKET_DIR, MARKET_PREFIX, "market_events")
    print(json.dumps({
        "checked_at": iso(now),
        "ncaam_live": status["scoreboard"].get("NCAAM", {}).get("live_events_now", 0),
        "ncaaw_live": status["scoreboard"].get("NCAAW", {}).get("live_events_now", 0),
        "settled_external_results": status["unique_external_settled_results"],
        "backfill_complete": status["backfill"]["complete"],
        "markets": market_status,
        "scoreboard_errors": sum(len(row.get("scoreboard_errors") or []) for row in status["scoreboard"].values()),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
