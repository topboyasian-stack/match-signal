#!/usr/bin/env python3
"""Build attribution-preserving, per-tour tennis player features from public match history.

Sources:
- Aneeshers/tennis-sackmann-archive: archival mirror of Jeff Sackmann's ATP/WTA
  match datasets (CC BY-NC-SA 4.0; non-commercial use only).
- ESPN public tennis scoreboards: completed singles matches newer than the archive.
- Match Signal's own eligible, pre-event settled records: last-resort recency supplement.

This is a paper/research feed. Missing external evidence is a no-pick, never a
fabricated 50/50 projection. ATP and WTA ratings are trained independently.
"""
from __future__ import annotations

import csv
import io
import json
import math
import re
import unicodedata
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUTPUT = DATA / "tennis_external_stats.json"
ARCHIVE = DATA / "tennis_prediction_archive.json"

ARCHIVE_ROOT = "https://raw.githubusercontent.com/Aneeshers/tennis-sackmann-archive/main"
ESPN_ROOT = "https://site.api.espn.com/apis/site/v2/sports/tennis"
TOURS = ("ATP", "WTA")
YEARS = (2024, 2025, 2026)
INITIAL_ELO = 1500.0
K_FACTOR = 24.0
CURRENT_YEAR_START = "20260101"
MIN_BACKTEST_MATCHES = 500
MAX_SELECTION_BRIER = 0.235
MIN_SELECTION_ACCURACY = 0.60
MIN_SELECTION_VALIDATION_MATCHES = 50
MIN_SELECTION_CONFIDENCE = 0.60
LICENSE = "CC BY-NC-SA 4.0 (non-commercial use only; share-alike)"
ATTRIBUTION = (
    "Match history compiled by Jeff Sackmann/Tennis Abstract; used via the "
    "Aneeshers/tennis-sackmann-archive mirror. https://github.com/Aneeshers/"
    "tennis-sackmann-archive. Original ATP/WTA datasets are CC BY-NC-SA 4.0. "
    "Live recent completed fixtures are supplemented from ESPN's public tennis scoreboard."
)
HEADERS = {"User-Agent": "MatchSignal-TennisResearch/1.0 (+https://github.com/topboyasian-stack/match-signal)"}
SESSION = requests.Session()
SESSION.headers.update(HEADERS)


def name_key(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]", "", text.lower())


def parse_day(value: Any) -> str | None:
    raw = str(value or "").strip()
    if re.fullmatch(r"\d{8}", raw):
        return raw
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(timezone.utc).strftime("%Y%m%d")
    except (ValueError, TypeError, OverflowError):
        return None


def parse_surface(value: Any) -> str | None:
    raw = str(value or "").strip().lower()
    if raw in {"hard", "clay", "grass", "carpet"}:
        return raw
    return None


def elo_probability(rating_a: float, rating_b: float) -> float:
    try:
        exponent = (float(rating_b) - float(rating_a)) / 400.0
        return 1.0 / (1.0 + (10.0 ** max(-12.0, min(12.0, exponent))))
    except (TypeError, ValueError, OverflowError):
        return 0.5


def _new_profile(name: str) -> dict[str, Any]:
    return {
        "name": name,
        "matches": 0,
        "wins": 0,
        "losses": 0,
        "results": [],
        "surfaces": {},
        "service": {
            "stat_matches": 0,
            "svpt": 0,
            "points_won": 0,
            "first_in": 0,
            "first_won": 0,
            "second_won": 0,
            "aces": 0,
            "double_faults": 0,
            "valid_svpt_matches": 0,
        },
        "last_match_date": None,
    }


def _safe_int(row: dict[str, Any], key: str) -> int | None:
    value = str(row.get(key) or "").strip()
    if not value:
        return None
    try:
        number = int(float(value))
        return number if number >= 0 else None
    except (ValueError, TypeError, OverflowError):
        return None


def _record_service(profile: dict[str, Any], row: dict[str, Any], prefix: str) -> None:
    svpt = _safe_int(row, f"{prefix}_svpt")
    first_in = _safe_int(row, f"{prefix}_1stIn")
    first_won = _safe_int(row, f"{prefix}_1stWon")
    second_won = _safe_int(row, f"{prefix}_2ndWon")
    aces = _safe_int(row, f"{prefix}_ace")
    double_faults = _safe_int(row, f"{prefix}_df")
    service = profile["service"]
    available = False
    if svpt is not None and first_won is not None and second_won is not None:
        points_won = first_won + second_won
        if points_won <= svpt:
            service["svpt"] += svpt
            service["points_won"] += points_won
            service["valid_svpt_matches"] += 1
            available = True
    if first_in is not None:
        service["first_in"] += first_in
        available = True
    if first_won is not None:
        service["first_won"] += first_won
        available = True
    if second_won is not None:
        service["second_won"] += second_won
        available = True
    if aces is not None:
        service["aces"] += aces
        available = True
    if double_faults is not None:
        service["double_faults"] += double_faults
        available = True
    if available:
        service["stat_matches"] += 1


def _load_csv(url: str) -> list[dict[str, str]]:
    response = SESSION.get(url, timeout=45)
    response.raise_for_status()
    response.encoding = response.encoding or "utf-8"
    return list(csv.DictReader(io.StringIO(response.text)))


def fetch_archive_matches() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    matches: list[dict[str, Any]] = []
    meta: dict[str, Any] = {}
    for tour in TOURS:
        lower = tour.lower()
        seen = 0
        last_date = None
        for year in YEARS:
            prefix = "atp" if tour == "ATP" else "wta"
            url = f"{ARCHIVE_ROOT}/{lower}/{prefix}_matches_{year}.csv"
            rows = _load_csv(url)
            for index, row in enumerate(rows):
                day = parse_day(row.get("tourney_date"))
                winner = str(row.get("winner_name") or "").strip()
                loser = str(row.get("loser_name") or "").strip()
                if not day or not winner or not loser or day > date.today().strftime("%Y%m%d"):
                    continue
                if not name_key(winner) or not name_key(loser) or name_key(winner) == name_key(loser):
                    continue
                matches.append({
                    "tour": tour, "date": day, "winner": winner, "loser": loser,
                    "surface": parse_surface(row.get("surface")),
                    "source": "Sackmann archive",
                    "source_order": index,
                    "winner_ace": _safe_int(row, "w_ace"), "loser_ace": _safe_int(row, "l_ace"),
                    "winner_df": _safe_int(row, "w_df"), "loser_df": _safe_int(row, "l_df"),
                    "winner_svpt": _safe_int(row, "w_svpt"), "loser_svpt": _safe_int(row, "l_svpt"),
                    "winner_1stIn": _safe_int(row, "w_1stIn"), "loser_1stIn": _safe_int(row, "l_1stIn"),
                    "winner_1stWon": _safe_int(row, "w_1stWon"), "loser_1stWon": _safe_int(row, "l_1stWon"),
                    "winner_2ndWon": _safe_int(row, "w_2ndWon"), "loser_2ndWon": _safe_int(row, "l_2ndWon"),
                    "winner_rank": _safe_int(row, "winner_rank"), "loser_rank": _safe_int(row, "loser_rank"),
                })
                seen += 1
                if last_date is None or day > last_date:
                    last_date = day
        meta[tour] = {"source": "Sackmann archive mirror", "match_rows": seen, "latest_match_date": last_date}
    return matches, meta


def fetch_recent_espn_matches(start_date: str, end_date: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    recent: list[dict[str, Any]] = []
    status: dict[str, Any] = {}
    start_iso = f"{start_date[:4]}-{start_date[4:6]}-{start_date[6:8]}"
    end_iso = f"{end_date[:4]}-{end_date[4:6]}-{end_date[6:8]}"
    for tour in TOURS:
        params = {"dates": f"{start_date}-{end_date}", "limit": 500}
        url = f"{ESPN_ROOT}/{tour.lower()}/scoreboard"
        try:
            response = SESSION.get(url, params=params, timeout=45)
            response.raise_for_status()
            board = response.json()
            event_count = 0
            added = 0
            for tournament in board.get("events", []) or []:
                tournament_name = tournament.get("name") or tournament.get("shortName") or "Tennis"
                for grouping in tournament.get("groupings", []) or []:
                    group_meta = grouping.get("grouping") or {}
                    draw = str(group_meta.get("displayName") or group_meta.get("slug") or "").lower()
                    if any(word in draw for word in ("double", "mixed", "team")):
                        continue
                    if draw and not any(word in draw for word in ("single", "atp", "wta", "men", "women", "ladies")):
                        continue
                    # The broad ESPN tour feed can expose both tours in one response.
                    # Keep tour identity tied to the grouping metadata, not the endpoint alone.
                    is_womens = any(word in draw for word in ("wta", "women", "ladies"))
                    is_mens = any(word in draw for word in ("atp", "men"))
                    if tour == "ATP" and is_womens and not is_mens:
                        continue
                    if tour == "WTA" and is_mens and not is_womens:
                        continue
                    for event in grouping.get("competitions", []) or []:
                        event_count += 1
                        state = (((event.get("status") or {}).get("type") or {}).get("completed"))
                        if not state:
                            continue
                        competitors = event.get("competitors") or []
                        if len(competitors) != 2:
                            continue
                        parsed = []
                        for competitor in competitors:
                            athlete = competitor.get("athlete") or {}
                            name = str(athlete.get("displayName") or competitor.get("displayName") or "").strip()
                            athlete_id = str(athlete.get("id") or competitor.get("id") or "").strip()
                            if not name or not athlete_id or " / " in name or " & " in name:
                                parsed = []
                                break
                            parsed.append((name, bool(competitor.get("winner"))))
                        if len(parsed) != 2 or parsed[0][1] == parsed[1][1]:
                            continue
                        winner = parsed[0][0] if parsed[0][1] else parsed[1][0]
                        loser = parsed[1][0] if parsed[0][1] else parsed[0][0]
                        day = parse_day(event.get("date"))
                        if not day or day < start_date or day > end_date:
                            continue
                        recent.append({
                            "tour": tour, "date": day, "winner": winner, "loser": loser,
                            "surface": parse_surface(event.get("surface") or tournament.get("surface")),
                            "source": "ESPN completed scoreboard",
                            "tournament": tournament_name,
                            "winner_ace": None, "loser_ace": None,
                            "winner_df": None, "loser_df": None,
                            "winner_svpt": None, "loser_svpt": None,
                            "winner_1stIn": None, "loser_1stIn": None,
                            "winner_1stWon": None, "loser_1stWon": None,
                            "winner_2ndWon": None, "loser_2ndWon": None,
                            "winner_rank": None, "loser_rank": None,
                        })
                        added += 1
            status[tour] = {
                "source": "ESPN public tennis scoreboard",
                "query_start": start_iso, "query_end": end_iso,
                "events_seen": event_count, "completed_matches_added": added, "error": None
            }
        except Exception as exc:
            status[tour] = {
                "source": "ESPN public tennis scoreboard",
                "query_start": start_iso, "query_end": end_iso,
                "events_seen": 0, "completed_matches_added": 0,
                "error": f"{type(exc).__name__}: {exc}"
            }
    return recent, status


def load_eligible_archive_matches(after_by_tour: dict[str, str]) -> list[dict[str, Any]]:
    try:
        rows = json.loads(ARCHIVE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    matches = []
    for row in rows if isinstance(rows, list) else []:
        if str(row.get("sport") or "").lower() != "tennis":
            continue
        tour = str(row.get("league") or row.get("tour") or "").upper()
        if tour not in TOURS:
            continue
        if not (
            row.get("settled") is True
            and row.get("evaluation_eligible") is True
            and row.get("capture_status") == "PRE_EVENT"
            and row.get("actual") in {"p1", "p2"}
        ):
            continue
        day = parse_day(row.get("start_time"))
        if not day or day <= str(after_by_tour.get(tour) or "00000000") or day > date.today().strftime("%Y%m%d"):
            continue
        p1, p2 = str(row.get("player_1") or "").strip(), str(row.get("player_2") or "").strip()
        if not p1 or not p2 or not name_key(p1) or not name_key(p2) or name_key(p1) == name_key(p2):
            continue
        winner, loser = (p1, p2) if row.get("actual") == "p1" else (p2, p1)
        matches.append({
            "tour": tour, "date": day, "winner": winner, "loser": loser,
            "surface": parse_surface(row.get("surface")),
            "source": "Match Signal eligible pre-event result",
            "winner_ace": None, "loser_ace": None, "winner_df": None, "loser_df": None,
            "winner_svpt": None, "loser_svpt": None, "winner_1stIn": None, "loser_1stIn": None,
            "winner_1stWon": None, "loser_1stWon": None, "winner_2ndWon": None, "loser_2ndWon": None,
            "winner_rank": None, "loser_rank": None,
        })
    return matches


def build_statistics(matches: list[dict[str, Any]], archive_rows: list[dict[str, Any]]) -> dict[str, Any]:
    players: dict[str, dict[str, dict[str, Any]]] = {tour: {} for tour in TOURS}
    overall_elo: dict[str, dict[str, float]] = {tour: {} for tour in TOURS}
    surface_elo: dict[str, dict[str, dict[str, float]]] = {tour: defaultdict(dict) for tour in TOURS}
    surface_counts: dict[str, dict[str, dict[str, int]]] = {tour: defaultdict(dict) for tour in TOURS}
    h2h: dict[str, dict[str, dict[str, Any]]] = {tour: {} for tour in TOURS}
    backtest: dict[str, list[dict[str, Any]]] = {tour: [] for tour in TOURS}
    current_match_count: dict[str, int] = {tour: 0 for tour in TOURS}
    processed_keys: dict[str, set[tuple[str, str, str]]] = {tour: set() for tour in TOURS}
    processed_pair_dates: dict[tuple[str, str, str], list[tuple[str, str]]] = defaultdict(list)
    latest_match_date: dict[str, str | None] = {tour: None for tour in TOURS}

    def get_profile(tour: str, name: str) -> dict[str, Any]:
        key = name_key(name)
        if not key:
            raise ValueError("A valid normalized player name is required")
        if key not in players[tour]:
            players[tour][key] = _new_profile(name)
        elif len(name) > len(str(players[tour][key].get("name") or "")):
            players[tour][key]["name"] = name
        overall_elo[tour].setdefault(key, INITIAL_ELO)
        return players[tour][key]

    def apply_match(match: dict[str, Any], *, validate: bool) -> None:
        tour = match["tour"]
        winner_name, loser_name = match["winner"], match["loser"]
        winner_key, loser_key = name_key(winner_name), name_key(loser_name)
        if not winner_key or not loser_key or winner_key == loser_key:
            return
        day = match["date"]
        surface = match.get("surface")
        pair_a, pair_b = sorted((winner_key, loser_key))
        dedup = (day, pair_a, pair_b)
        if dedup in processed_keys[tour]:
            return
        pair_key = (tour, pair_a, pair_b)
        source = str(match.get("source") or "unknown")
        day_value = datetime.strptime(day, "%Y%m%d").date()
        # External datasets store tournament-start dates, while ESPN stores a
        # match date. Avoid counting the same player-pair encounter twice at a
        # source boundary when those two dates differ by up to six days.
        if any(
            previous_source != source
            and abs((day_value - datetime.strptime(previous_day, "%Y%m%d").date()).days) <= 6
            for previous_day, previous_source in processed_pair_dates[pair_key]
        ):
            return
        processed_keys[tour].add(dedup)
        processed_pair_dates[pair_key].append((day, source))

        pw = get_profile(tour, winner_name)
        pl = get_profile(tour, loser_name)
        rw = overall_elo[tour][winner_key]
        rl = overall_elo[tour][loser_key]
        p_overall_winner = elo_probability(rw, rl)
        p_surface_winner = p_overall_winner
        mix = 0.0
        if surface:
            surface_elo[tour][surface].setdefault(winner_key, INITIAL_ELO)
            surface_elo[tour][surface].setdefault(loser_key, INITIAL_ELO)
            sw = surface_elo[tour][surface][winner_key]
            sl = surface_elo[tour][surface][loser_key]
            p_surface_winner = elo_probability(sw, sl)
            n_w = surface_counts[tour][surface].get(winner_key, 0)
            n_l = surface_counts[tour][surface].get(loser_key, 0)
            mix = min(0.25, 0.25 * min(n_w, n_l) / 10.0)
        p = p_overall_winner * (1.0 - mix) + p_surface_winner * mix
        if validate and day >= CURRENT_YEAR_START:
            backtest[tour].append({"p": p, "actual": 1.0})

        # Record results only after the pre-match forecast has been captured.
        pw["matches"] += 1
        pw["wins"] += 1
        pl["matches"] += 1
        pl["losses"] += 1
        pw["results"].append({"date": day, "win": True, "surface": surface})
        pl["results"].append({"date": day, "win": False, "surface": surface})
        pw["last_match_date"] = day
        pl["last_match_date"] = day
        if surface:
            for profile, won, key in ((pw, True, winner_key), (pl, False, loser_key)):
                sb = profile["surfaces"].setdefault(surface, {"matches": 0, "wins": 0, "losses": 0, "results": []})
                sb["matches"] += 1
                if won:
                    sb["wins"] += 1
                else:
                    sb["losses"] += 1
                sb["results"].append({"date": day, "win": won})
        _record_service(pw, {**match,
            "w_svpt": match.get("winner_svpt"), "w_1stIn": match.get("winner_1stIn"),
            "w_1stWon": match.get("winner_1stWon"), "w_2ndWon": match.get("winner_2ndWon"),
            "w_ace": match.get("winner_ace"), "w_df": match.get("winner_df")}, "w")
        _record_service(pl, {**match,
            "w_svpt": match.get("loser_svpt"), "w_1stIn": match.get("loser_1stIn"),
            "w_1stWon": match.get("loser_1stWon"), "w_2ndWon": match.get("loser_2ndWon"),
            "w_ace": match.get("loser_ace"), "w_df": match.get("loser_df")}, "w")

        pair_a, pair_b = sorted((winner_key, loser_key))
        pair_key = f"{pair_a}|{pair_b}"
        h = h2h[tour].setdefault(pair_key, {"a": pair_a, "b": pair_b, "matches": 0, "a_wins": 0, "b_wins": 0})
        h["matches"] += 1
        h["a_wins" if winner_key == pair_a else "b_wins"] += 1

        # Each player rating is updated only after the forecast/score was recorded.
        overall_elo[tour][winner_key] = rw + K_FACTOR * (1.0 - p_overall_winner)
        overall_elo[tour][loser_key] = rl - K_FACTOR * (1.0 - p_overall_winner)
        if surface:
            surface_elo[tour][surface][winner_key] = sw + K_FACTOR * (1.0 - p_surface_winner)
            surface_elo[tour][surface][loser_key] = sl - K_FACTOR * (1.0 - p_surface_winner)
            surface_counts[tour][surface][winner_key] = surface_counts[tour][surface].get(winner_key, 0) + 1
            surface_counts[tour][surface][loser_key] = surface_counts[tour][surface].get(loser_key, 0) + 1
        if latest_match_date[tour] is None or day > latest_match_date[tour]:
            latest_match_date[tour] = day
        if day >= CURRENT_YEAR_START:
            current_match_count[tour] += 1

    # The archive CSVs are already ordered largely chronologically; stable sorting
    # retains their match sequence for matches sharing a tournament-date.
    csv_matches = sorted(
        matches,
        key=lambda m: (m["tour"], m["date"], int(m.get("source_order") or 0))
    )
    for match in csv_matches:
        apply_match(match, validate=True)
    archive_by_tour = {
        tour: max((m["date"] for m in csv_matches if m["tour"] == tour), default="00000000")
        for tour in TOURS
    }
    # Recent ESPN matches and then eligible settled records extend the archived history.
    recent = sorted(
        [m for m in archive_rows if m["date"] > archive_by_tour.get(m["tour"], "00000000")],
        key=lambda m: (m["date"], m["tour"], name_key(m["winner"]), name_key(m["loser"]))
    )
    for match in recent:
        apply_match(match, validate=False)

    def service_summary(profile: dict[str, Any]) -> dict[str, Any]:
        s = profile["service"]
        def ratio(a, b):
            return round(a / b, 4) if b else None
        return {
            "stat_matches": s["stat_matches"],
            "service_points": s["svpt"],
            "service_points_won_pct": ratio(s["points_won"], s["svpt"]),
            "first_serve_in_pct": ratio(s["first_in"], s["svpt"]),
            "first_serve_won_pct": ratio(s["first_won"], s["first_in"]),
            "second_serve_won_pct": ratio(s["second_won"], max(0, s["svpt"] - s["first_in"])),
            "aces": s["aces"],
            "double_faults": s["double_faults"],
            "ace_per_service_point": ratio(s["aces"], s["svpt"]),
            "double_fault_per_service_point": ratio(s["double_faults"], s["svpt"]),
        }

    output_players: dict[str, dict[str, dict[str, Any]]] = {tour: {} for tour in TOURS}
    for tour in TOURS:
        for key, profile in players[tour].items():
            results = sorted(profile["results"], key=lambda r: r["date"])
            last10 = results[-10:]
            last20 = results[-20:]
            surfaces = {}
            for surface, sb in profile["surfaces"].items():
                recent_surface = sorted(sb["results"], key=lambda r: r["date"])[-10:]
                surfaces[surface] = {
                    "matches": sb["matches"], "wins": sb["wins"], "losses": sb["losses"],
                    "elo": round(surface_elo[tour][surface].get(key, INITIAL_ELO), 2),
                    "recent_matches": len(recent_surface),
                    "recent_win_rate": round(sum(1 for r in recent_surface if r["win"]) / len(recent_surface), 4) if recent_surface else None,
                }
            output_players[tour][key] = {
                "name": profile["name"],
                "matches": profile["matches"], "wins": profile["wins"], "losses": profile["losses"],
                "elo": round(overall_elo[tour].get(key, INITIAL_ELO), 2),
                "last_match_date": profile["last_match_date"],
                "last10": "".join("W" if r["win"] else "L" for r in last10),
                "recent_win_rate_10": round(sum(1 for r in last10 if r["win"]) / len(last10), 4) if last10 else None,
                "recent_win_rate_20": round(sum(1 for r in last20 if r["win"]) / len(last20), 4) if last20 else None,
                "surface_matches": surfaces,
                "service": service_summary(profile),
            }
    validation = {}
    for tour in TOURS:
        sample = backtest[tour]
        brier = sum((row["p"] - row["actual"]) ** 2 for row in sample) / len(sample) if sample else None
        accuracy = sum(row["p"] >= 0.5 for row in sample) / len(sample) if sample else None
        high_confidence = [
            row for row in sample
            if max(float(row["p"]), 1.0 - float(row["p"])) >= MIN_SELECTION_CONFIDENCE
        ]
        high_brier = (
            sum((row["p"] - row["actual"]) ** 2 for row in high_confidence) / len(high_confidence)
            if high_confidence else None
        )
        high_accuracy = (
            sum(row["p"] >= 0.5 for row in high_confidence) / len(high_confidence)
            if high_confidence else None
        )
        selection_pass = (
            len(high_confidence) >= MIN_SELECTION_VALIDATION_MATCHES
            and high_brier is not None and high_brier <= MAX_SELECTION_BRIER
            and high_accuracy is not None and high_accuracy >= MIN_SELECTION_ACCURACY
        )
        passed = (
            len(sample) >= MIN_BACKTEST_MATCHES
            and brier is not None and brier <= MAX_SELECTION_BRIER
            and accuracy is not None and accuracy >= MIN_SELECTION_ACCURACY
            and selection_pass
        )
        validation[tour] = {
            "method": "chronological Elo walk-forward; each 2026 fixture predicted before its result updated ratings",
            "sample_size": len(sample),
            "accuracy": round(accuracy, 4) if accuracy is not None else None,
            "brier_score": round(brier, 5) if brier is not None else None,
            "coin_flip_brier_baseline": 0.25,
            "selection_confidence_threshold": MIN_SELECTION_CONFIDENCE,
            "selection_validation": {
                "sample_size": len(high_confidence),
                "accuracy": round(high_accuracy, 4) if high_accuracy is not None else None,
                "brier_score": round(high_brier, 5) if high_brier is not None else None,
                "minimum_sample_size": MIN_SELECTION_VALIDATION_MATCHES,
                "passed": bool(selection_pass),
            },
            "minimum_sample_size": MIN_BACKTEST_MATCHES,
            "maximum_brier_to_pass": MAX_SELECTION_BRIER,
            "minimum_accuracy_to_pass": MIN_SELECTION_ACCURACY,
            "passed": bool(passed),
        }

    compact_h2h = {
        tour: {key: value for key, value in h2h[tour].items() if value["matches"] >= 2}
        for tour in TOURS
    }
    return {
        "players": output_players,
        "head_to_head": compact_h2h,
        "validation": validation,
        "latest_match_date": latest_match_date,
        "current_year_source_matches": current_match_count,
    }


def main() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    today = datetime.now(timezone.utc).date()
    try:
        csv_matches, source_meta = fetch_archive_matches()
    except Exception as exc:
        # Fail closed rather than replacing a verified model with empty statistics.
        raise SystemExit(f"External tennis match-history fetch failed: {type(exc).__name__}: {exc}") from exc
    last_csv_day = {tour: max((m["date"] for m in csv_matches if m["tour"] == tour), default="00000000") for tour in TOURS}
    recent_start = min(last_csv_day.values())
    recent_end = (today - timedelta(days=1)).strftime("%Y%m%d")
    try:
        espn_matches, espn_status = fetch_recent_espn_matches(recent_start, recent_end)
        espn_matches = [
            m for m in espn_matches
            if m["date"] > last_csv_day.get(m["tour"], "00000000")
        ]
    except Exception as exc:
        espn_matches = []
        espn_status = {tour: {"source": "ESPN public tennis scoreboard", "error": f"{type(exc).__name__}: {exc}"} for tour in TOURS}
    recent_source_dates = {
        tour: max((m["date"] for m in espn_matches if m["tour"] == tour), default=last_csv_day.get(tour, "00000000"))
        for tour in TOURS
    }
    archive_matches = load_eligible_archive_matches(recent_source_dates)
    combined_recent = sorted(
        espn_matches + archive_matches,
        key=lambda m: (m["date"], m["tour"], name_key(m["winner"]), name_key(m["loser"]))
    )
    # Avoid duplicate name-pair fixtures within the same week across ESPN and the
    # eligible internal archive (the mirror stores tournament date, ESPN match date).
    deduped_recent: list[dict[str, Any]] = []
    seen_pairs: dict[tuple[str, str, str], list[str]] = defaultdict(list)
    for match in combined_recent:
        pair = tuple(sorted((name_key(match["winner"]), name_key(match["loser"]))))
        key = (match["tour"], pair[0], pair[1])
        day = match["date"]
        if any(abs((datetime.strptime(day, "%Y%m%d") - datetime.strptime(previous, "%Y%m%d")).days) <= 6 for previous in seen_pairs[key]):
            continue
        deduped_recent.append(match)
        seen_pairs[key].append(day)

    built = build_statistics(csv_matches, deduped_recent)
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "mode": "PAPER_RESEARCH_ONLY",
        "external_statistics_source": "Jeff Sackmann/Tennis Abstract ATP/WTA match-history archive mirror",
        "external_statistics_attribution": ATTRIBUTION,
        "license": LICENSE,
        "archive_source": "https://github.com/Aneeshers/tennis-sackmann-archive",
        "archive_years": list(YEARS),
        "archive_latest_match_dates": {tour: source_meta[tour]["latest_match_date"] for tour in TOURS},
        "recent_results": {
            "source": "ESPN public tennis scoreboard, with eligible settled pre-event Match Signal results as supplement",
            "espn_status": espn_status,
            "matches_added_after_archive": len(deduped_recent),
            "archive_supplement_rows": len(archive_matches),
        },
        "source_meta": source_meta,
        "validation": built["validation"],
        "latest_match_date": built["latest_match_date"],
        "current_year_source_matches": built["current_year_source_matches"],
        "player_count_by_tour": {tour: len(built["players"][tour]) for tour in TOURS},
        "h2h_pair_count_by_tour": {tour: len(built["head_to_head"][tour]) for tour in TOURS},
        "players": built["players"],
        "head_to_head": built["head_to_head"],
        "policy": {
            "no_missing_player_fallback": "If both players do not have sufficient separate-tour match history, no pick is emitted.",
            "selection_gate": {
                "minimum_matches_each_player": 8,
                "minimum_recent_matches_each_player": 5,
                "maximum_days_since_last_match": 180,
                "minimum_match_confidence": 0.60,
                "validation_must_pass": True,
                "current_market_gate": "Unchanged: fresh exact market and existing price/value rules still required.",
            },
            "rankings": "ESPN ranking endpoint was empty on 2027-01-01; stale June 2026 ranking snapshots are not used as current ranks.",
        },
    }
    OUTPUT.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({
        "output": str(OUTPUT.relative_to(ROOT)),
        "generated_at": report["generated_at"],
        "archive_rows": sum(source_meta[tour]["match_rows"] for tour in TOURS),
        "latest_match_date": report["latest_match_date"],
        "player_count_by_tour": report["player_count_by_tour"],
        "validation": report["validation"],
        "espn_recent_match_count": report["recent_results"]["matches_added_after_archive"],
        "license": LICENSE,
    }, indent=2))


if __name__ == "__main__":
    main()
