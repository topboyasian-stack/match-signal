"""Extend tennis fixture discovery beyond the daily 7-day board.

The production forward window collects ATP and WTA singles independently and
re-scores all upcoming fixtures from the external Elo/statistics snapshot. ATP
and WTA must pass their own chronological walk-forward validation and per-player
history gates before becoming model candidates. The canonical live market gates
remain downstream and paper-only. This step never fabricates fixtures and never
adds doubles or placeholder players.
"""
from __future__ import annotations

import json
import math
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from predict_today import (
    TENNIS_LEAGUES,
    build_tennis_form,
    fetch_scoreboard,
    flatten_tennis_board,
    tennis_fixture_quality,
    tennis_prediction,
    tennis_rankings,
    infer_tennis_tour,
    mark_tennis_watch_projection,
)
from tennis_external_stats import name_key


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def load(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default



def _external_age_days(value):
    day = str(value or "").strip()
    try:
        if re.fullmatch(r"\d{8}", day):
            parsed = datetime.strptime(day, "%Y%m%d").date()
        else:
            parsed = datetime.fromisoformat(day.replace("Z", "+00:00")).date()
        return (datetime.now(timezone.utc).date() - parsed).days
    except (ValueError, TypeError, OverflowError):
        return None


def _probability_from_elo(p1_elo, p2_elo):
    try:
        exponent = max(-12.0, min(12.0, (float(p2_elo) - float(p1_elo)) / 400.0))
        return max(0.02, min(0.98, 1.0 / (1.0 + 10.0 ** exponent)))
    except (TypeError, ValueError, OverflowError):
        return 0.5


def _clear_tennis_pick(row, status, reason, report):
    """Do not publish a guessed winner when either player's evidence is absent."""
    row["probabilities"] = {"p1": None, "p2": None}
    row["pick"] = None
    row["confidence"] = None
    row["probability"] = None
    row["model_probability"] = None
    row["model_fair_odds"] = None
    row["model_edge_vs_market"] = None
    row["betting_qualified"] = False
    row["qualified_for_builder"] = False
    row["research_only"] = True
    row["watch_projection"] = True
    row["forward_watch"] = True
    row["paper_only"] = True
    row["live_eligible"] = False
    row["prediction_status"] = "watch_projection"
    row["projection_tier"] = "baseline_plus_enrichment"
    row["evidence_depth"] = "external_history_insufficient_no_pick"
    row["qualification_status"] = "TENNIS_EXTERNAL_HISTORY_INSUFFICIENT_NOT_QUALIFIED"
    row["candidate_status"] = "TENNIS_EXTERNAL_HISTORY_INSUFFICIENT_NOT_QUALIFIED"
    row["model_candidate_status"] = "TENNIS_EXTERNAL_HISTORY_INSUFFICIENT_NOT_QUALIFIED"
    row["model"] = "No tennis pick: external player-history requirement not met"
    row["decision"] = "NO PICK · INSUFFICIENT EXTERNAL HISTORY"
    analytics = row.setdefault("analytics", {})
    analytics["set_win_prob"] = {"p1": None, "p2": None}
    analytics["straight_sets"] = {"p1": None, "p2": None}
    analytics["three_sets"] = None
    analytics["expected_sets"] = None
    analytics["expected_games"] = None
    analytics["total_games"] = {
        "line": None, "over": None, "under": None, "pick": None,
        "source": "suppressed because external player history is insufficient",
    }
    analytics["games_handicap"] = {"estimated_margin_p1": None, "pick": None}
    row["external_stats_model"] = {
        "status": status,
        "reason": reason,
        "source": report.get("external_statistics_attribution"),
        "license": report.get("license"),
        "validation": report.get("validation", {}).get(str(row.get("league") or "").upper(), {}),
        "generated_at": report.get("generated_at"),
    }
    row["coverage"] = {
        **(row.get("coverage") or {}),
        "external_stats_refreshed": True,
        "external_stats_status": status,
        "external_stats_generated_at": report.get("generated_at"),
        "external_stats_blocker": reason,
    }


def apply_external_tennis_model(row, report):
    """Use independently validated ATP/WTA Elo evidence; current market gates remain downstream."""
    if str(row.get("sport") or "").lower() != "tennis":
        return
    try:
        start = datetime.fromisoformat(str(row.get("start_time") or "").replace("Z", "+00:00"))
        if start <= datetime.now(timezone.utc):
            return
    except (ValueError, TypeError):
        return

    # The probability was just recomputed from this external-stat snapshot.
    # The selective gate uses calculated_at (not only the data file timestamp)
    # to enforce its pre-kickoff 12-hour model-age requirement.
    row["calculated_at"] = report.get("generated_at") or datetime.now(timezone.utc).isoformat()

    tour = str(row.get("league") or row.get("tour") or "").upper()
    if tour not in {"ATP", "WTA"}:
        _clear_tennis_pick(row, "NO_TOUR_STATS", "tour identity is not ATP or WTA", report)
        return

    players = (report.get("players") or {}).get(tour) or {}
    p1_name = str(row.get("player_1") or "").strip()
    p2_name = str(row.get("player_2") or "").strip()
    p1_key, p2_key = name_key(p1_name), name_key(p2_name)
    p1, p2 = players.get(p1_key), players.get(p2_key)
    if not p1 or not p2 or p1_key == p2_key:
        _clear_tennis_pick(
            row, "NO_MATCHED_EXTERNAL_HISTORY",
            "one or both players could not be matched to the external tour-history source",
            report,
        )
        return

    p1_matches, p2_matches = int(p1.get("matches") or 0), int(p2.get("matches") or 0)
    min_projection_matches = 5
    if min(p1_matches, p2_matches) < min_projection_matches:
        _clear_tennis_pick(
            row, "INSUFFICIENT_MATCH_SAMPLE",
            f"minimum {min_projection_matches} prior matches per player required; found {p1_matches} and {p2_matches}",
            report,
        )
        return

    p1_elo, p2_elo = float(p1.get("elo") or 1500), float(p2.get("elo") or 1500)
    p_overall = _probability_from_elo(p1_elo, p2_elo)
    p_surface = p_overall
    surface_mix = 0.0
    surface = str(row.get("surface") or "").strip().lower()
    supported_surfaces = {"hard", "clay", "grass", "carpet"}
    surface_one = (p1.get("surface_matches") or {}).get(surface) if surface in supported_surfaces else None
    surface_two = (p2.get("surface_matches") or {}).get(surface) if surface in supported_surfaces else None
    if surface_one and surface_two:
        n_surface_one, n_surface_two = int(surface_one.get("matches") or 0), int(surface_two.get("matches") or 0)
        if min(n_surface_one, n_surface_two) >= 5:
            p_surface = _probability_from_elo(surface_one.get("elo") or 1500, surface_two.get("elo") or 1500)
            surface_mix = min(0.25, 0.25 * min(n_surface_one, n_surface_two) / 10.0)
    probability_p1 = max(0.02, min(0.98, p_overall * (1.0 - surface_mix) + p_surface * surface_mix))
    probability_p2 = 1.0 - probability_p1
    pick = "p1" if probability_p1 >= probability_p2 else "p2"
    confidence = max(probability_p1, probability_p2)

    validation = (report.get("validation") or {}).get(tour) or {}
    validation_passed = validation.get("passed") is True
    p1_age = _external_age_days(p1.get("last_match_date"))
    p2_age = _external_age_days(p2.get("last_match_date"))
    p1_recent_count, p2_recent_count = len(str(p1.get("last10") or "")), len(str(p2.get("last10") or ""))
    selection_blockers = []
    if not validation_passed:
        selection_blockers.append("tour-specific external Elo walk-forward gate did not pass")
    if min(p1_matches, p2_matches) < 8:
        selection_blockers.append("minimum 8 lifetime tour-history matches per player not met")
    if min(p1_recent_count, p2_recent_count) < 5:
        selection_blockers.append("minimum 5 recent recorded matches per player not met")
    if p1_age is None or p2_age is None or max(p1_age, p2_age) > 180:
        selection_blockers.append("one or both player histories are older than 180 days")
    if confidence < 0.60:
        selection_blockers.append("model confidence below 60% selection threshold")

    # Set/match analytics are recalculated from the externally estimated match
    # probability rather than keeping the former rank/form-only 50/50 analytics.
    lo, hi = 0.001, 0.999
    for _ in range(70):
        q = (lo + hi) / 2
        if 3 * q * q - 2 * q * q * q < probability_p1:
            lo = q
        else:
            hi = q
    set_p1 = (lo + hi) / 2
    set_p2 = 1.0 - set_p1
    straight_p1, straight_p2 = set_p1 ** 2, set_p2 ** 2
    three_sets = 2.0 * set_p1 * set_p2
    expected_sets = 2.0 + three_sets
    competitiveness = 1.0 - 2.0 * abs(set_p1 - 0.5)
    expected_games_per_set = 9.5 + 1.5 * competitiveness
    expected_total_games = expected_games_per_set * expected_sets
    total_line = 22.5
    try:
        prior_line = float((row.get("analytics") or {}).get("total_games", {}).get("line"))
        if math.isfinite(prior_line) and 0 < prior_line <= 100:
            total_line = prior_line
    except (TypeError, ValueError):
        pass
    over_games = 1.0 / (1.0 + math.exp(max(-30, min(30, -(expected_total_games - total_line) / 2.5))))
    p1_games = 6.2 * set_p1 + 5.4 * set_p2
    p2_games = 6.2 * set_p2 + 5.4 * set_p1
    row["probabilities"] = {"p1": round(probability_p1, 4), "p2": round(probability_p2, 4)}
    row["pick"] = pick
    row["confidence"] = round(confidence, 4)
    row["probability"] = round(confidence, 4)
    row["model_probability"] = round(confidence, 4)
    row["model_fair_odds"] = round(1.0 / confidence, 3)
    row["model_edge_vs_market"] = None
    row["form"] = {
        "p1": p1.get("recent_win_rate_10"),
        "p2": p2.get("recent_win_rate_10"),
        "p1_last10": p1.get("last10") or "",
        "p2_last10": p2.get("last10") or "",
    }
    row.setdefault("analytics", {})
    row["analytics"]["set_win_prob"] = {"p1": round(set_p1, 4), "p2": round(set_p2, 4)}
    row["analytics"]["straight_sets"] = {"p1": round(straight_p1, 4), "p2": round(straight_p2, 4)}
    row["analytics"]["three_sets"] = round(three_sets, 4)
    row["analytics"]["expected_sets"] = round(expected_sets, 2)
    row["analytics"]["expected_games"] = round(expected_total_games, 2)
    row["analytics"]["total_games"] = {
        **(row["analytics"].get("total_games") or {}),
        "line": total_line,
        "over": round(over_games, 4),
        "under": round(1.0 - over_games, 4),
        "pick": "over" if over_games >= 0.5 else "under",
        "base_model_over": round(over_games, 4),
        "base_model_under": round(1.0 - over_games, 4),
        "source": "external match-history Elo + expected-sets conditional total-games estimate",
        "external_stats_used": True,
    }
    margin = p1_games - p2_games
    row["analytics"]["games_handicap"] = {
        "estimated_margin_p1": round(margin, 2),
        "pick": "p1" if margin >= 0 else "p2",
    }
    row["model"] = "External ATP/WTA match-history Elo + conditional surface Elo; form and service statistics attached"
    row["source_engine"] = "tennis_external_stats_model"
    row["evidence_depth"] = "external_elo_surface_form_service_stats"
    row["projection_tier"] = "external_model" if not selection_blockers else "research_model"
    row["qualification_status"] = "TENNIS_EXTERNAL_ELO_MODEL_GATE_NOT_QUALIFIED"
    row["candidate_status"] = "TENNIS_EXTERNAL_ELO_MODEL_GATE_NOT_QUALIFIED"
    row["model_candidate_status"] = "TENNIS_EXTERNAL_ELO_MODEL_GATE_NOT_QUALIFIED"
    row["prediction_status"] = "watch_projection"
    row["betting_qualified"] = False
    row["qualified_for_builder"] = False
    row["research_only"] = True
    row["watch_projection"] = True
    row["forward_watch"] = True
    row["paper_only"] = True
    row["live_eligible"] = False
    if not selection_blockers:
        # This clears only the model-evidence gate. The UI's existing live,
        # exact-market, quote-freshness, edge and expected-return gates still decide
        # whether the row appears in Qualified Best / the Odds Builder.
        row["qualification_status"] = "BETTING_QUALIFIED_EXTERNAL_ELO_PAPER"
        row["candidate_status"] = "BETTING_QUALIFIED_EXTERNAL_ELO_PAPER"
        row["model_candidate_status"] = "BETTING_QUALIFIED_EXTERNAL_ELO_PAPER"
        row["prediction_status"] = "qualified_candidate"
        row["betting_qualified"] = True
        row["qualified_for_builder"] = True
        row["research_only"] = False
        row["watch_projection"] = False
        row["forward_watch"] = False
        row["projection_tier"] = "validated_external_model"
    row["decision"] = "PAPER ONLY · EXTERNAL STATS"
    row["external_stats_model"] = {
        "status": "MODEL_GATE_PASSED" if not selection_blockers else "ESTIMATE_PUBLISHED_SELECTION_HELD",
        "source": report.get("external_statistics_attribution"),
        "license": report.get("license"),
        "generated_at": report.get("generated_at"),
        "validation": validation,
        "model": "separate ATP/WTA Elo, K=24, with surface Elo blend only after surface history",
        "overall_elo_probability_p1": round(p_overall, 4),
        "surface_elo_probability_p1": round(p_surface, 4),
        "surface_blend_weight": round(surface_mix, 3),
        "players": {
            "p1": {
                "name": p1_name, "matches": p1_matches, "wins": p1.get("wins"), "losses": p1.get("losses"),
                "elo": p1.get("elo"), "last_match_date": p1.get("last_match_date"),
                "days_since_last_match": p1_age, "last10": p1.get("last10"),
                "recent_win_rate_10": p1.get("recent_win_rate_10"),
                "recent_win_rate_20": p1.get("recent_win_rate_20"),
                "surface_matches": p1.get("surface_matches"), "service": p1.get("service"),
            },
            "p2": {
                "name": p2_name, "matches": p2_matches, "wins": p2.get("wins"), "losses": p2.get("losses"),
                "elo": p2.get("elo"), "last_match_date": p2.get("last_match_date"),
                "days_since_last_match": p2_age, "last10": p2.get("last10"),
                "recent_win_rate_10": p2.get("recent_win_rate_10"),
                "recent_win_rate_20": p2.get("recent_win_rate_20"),
                "surface_matches": p2.get("surface_matches"), "service": p2.get("service"),
            },
        },
        "selection_blockers": selection_blockers,
        "selection_gate": {
            "minimum_matches_each_player": 8,
            "minimum_recent_matches_each_player": 5,
            "maximum_days_since_last_match": 180,
            "minimum_match_confidence": 0.60,
            "current_market_gate": "still required downstream; this model flag does not approve stale/missing odds",
        },
    }
    row["coverage"] = {
        **(row.get("coverage") or {}),
        "external_stats_refreshed": True,
        "external_stats_status": row["external_stats_model"]["status"],
        "external_stats_generated_at": report.get("generated_at"),
        "external_stats_blocker": "; ".join(selection_blockers) if selection_blockers else None,
        "external_stats_match_count_p1": p1_matches,
        "external_stats_match_count_p2": p2_matches,
    }


def main() -> None:
    today = datetime.now(timezone.utc).date()
    end = today + timedelta(days=14)
    form_start = today - timedelta(days=60)
    predictions = load(DATA / "predictions.json", [])
    if not isinstance(predictions, list):
        predictions = []
    external_stats = load(DATA / "tennis_external_stats.json", {})

    existing = {str(p.get("event_id")) for p in predictions if p.get("event_id")}
    existing_tennis_index = {
        str(row.get("event_id")): index
        for index, row in enumerate(predictions)
        if row.get("event_id") and str(row.get("sport") or "").lower() == "tennis"
    }
    status = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "window_days": 14,
        "scope": "ATP + WTA singles; ATP calibrated, WTA research-only",
        "tours": {},
    }

    rankings_by_tour = {tour: tennis_rankings(tour) for tour in TENNIS_LEAGUES}
    form_by_tour = {
        tour: build_tennis_form(tour, form_start, today - timedelta(days=1))
        for tour in TENNIS_LEAGUES
    }
    market_tour_re = re.compile(r"\bwta\b|\bwomen(?:'s)?\b|\bladies\b", re.I)
    market_atp_re = re.compile(r"\batp\b|\bmen(?:'s)?\b", re.I)

    for source_tour in TENNIS_LEAGUES:
        bucket = {"source": "ESPN public tennis scoreboard", "events_seen": 0, "valid_singles": 0, "new_predictions": 0, "reclassified_existing": 0, "rejected": {}, "error": None}
        try:
            board = fetch_scoreboard("tennis", source_tour.lower(), f"{today:%Y%m%d}-{end:%Y%m%d}")
            for event in flatten_tennis_board(board):
                if event.get("status", {}).get("type", {}).get("completed"):
                    continue
                bucket["events_seen"] += 1
                valid, reason = tennis_fixture_quality(event)
                if not valid:
                    bucket["rejected"][reason] = bucket["rejected"].get(reason, 0) + 1
                    continue
                bucket["valid_singles"] += 1
                event_id = str(event.get("id") or "")
                if not event_id:
                    continue

                tour = infer_tennis_tour(event, source_tour, rankings_by_tour)
                existing_index = existing_tennis_index.get(event_id)
                existing_row = predictions[existing_index] if existing_index is not None else None
                if event_id in existing and existing_index is None:
                    # Event IDs from other sports must never be overwritten by a
                    # tennis discovery row.
                    continue

                if existing_row and not existing_row.get("settled"):
                    market_league = str((existing_row.get("sportybet_market_snapshot") or {}).get("league") or "")
                    market_says_wta = bool(market_tour_re.search(market_league))
                    market_says_atp = bool(market_atp_re.search(market_league))
                    if market_says_wta and not market_says_atp:
                        tour = "WTA"
                    elif market_says_atp and not market_says_wta:
                        tour = "ATP"

                    current_tour = str(existing_row.get("league") or existing_row.get("tour") or "").upper()
                    if tour in {"ATP", "WTA"} and tour != current_tour:
                        replacement = tennis_prediction(
                            event, tour, rankings_by_tour.get(tour, {}), form_by_tour.get(tour, {})
                        )
                        if replacement:
                            # Start with the resolved-tour forecast so ATP-only
                            # calibration features cannot leak into a WTA row.
                            # Preserve provider-observed quotes and market evidence.
                            for key, value in existing_row.items():
                                if key.startswith(("market_", "sportybet_", "bookmaker_")) or key in {
                                    "market_source", "odds_timestamp", "source_engine"
                                }:
                                    replacement[key] = value
                            qualification_status = (
                                "TENNIS_WTA_RESEARCH_ONLY_NOT_QUALIFIED"
                                if tour == "WTA"
                                else "TENNIS_FORWARD_WATCH_NOT_QUALIFIED"
                            )
                            evidence_depth = (
                                "wta_ranking_form_research_baseline"
                                if tour == "WTA"
                                else "tennis_forward_window_ranking_form_watch"
                            )
                            mark_tennis_watch_projection(replacement, qualification_status, evidence_depth)
                            replacement["coverage"] = {
                                **(existing_row.get("coverage") or {}),
                                "discovery_window_days": 14,
                                "fixture_source": "ESPN public tennis scoreboard",
                                "model_scope": "ATP calibrated prequential; WTA research-only",
                                "qualification": "research watch only; canonical betting gates unchanged",
                                "source_tour": source_tour,
                                "resolved_tour": tour,
                                "tour_identity_corrected": True,
                                "corrected_from_tour": current_tour,
                            }
                            predictions[existing_index] = replacement
                            bucket["reclassified_existing"] += 1
                    continue

                # Do not create a second row if an existing event was already
                # handled above or belongs to a non-tennis record.
                if event_id in existing:
                    continue

                prediction = tennis_prediction(event, tour, rankings_by_tour.get(tour, {}), form_by_tour.get(tour, {}))
                if not prediction:
                    bucket["rejected"]["prediction construction failed"] = bucket["rejected"].get("prediction construction failed", 0) + 1
                    continue
                qualification_status = (
                    "TENNIS_WTA_RESEARCH_ONLY_NOT_QUALIFIED"
                    if tour == "WTA"
                    else "TENNIS_FORWARD_WATCH_NOT_QUALIFIED"
                )
                evidence_depth = (
                    "wta_ranking_form_research_baseline"
                    if tour == "WTA"
                    else "tennis_forward_window_ranking_form_watch"
                )
                mark_tennis_watch_projection(prediction, qualification_status, evidence_depth)
                prediction["coverage"] = {
                    "discovery_window_days": 14,
                    "fixture_source": "ESPN public tennis scoreboard",
                    "model_scope": "ATP calibrated prequential; WTA research-only",
                    "qualification": "research watch only; canonical betting gates unchanged",
                    "source_tour": source_tour,
                    "resolved_tour": tour,
                }
                predictions.append(prediction)
                existing.add(event_id)
                existing_tennis_index[event_id] = len(predictions) - 1
                bucket["new_predictions"] += 1
        except Exception as exc:
            bucket["error"] = str(exc)
        status["tours"][source_tour] = bucket

    # Re-score every upcoming ATP/WTA match on the current external feature snapshot,
    # not only newly discovered fixture IDs. A live market gate is still evaluated later.
    for row in predictions:
        apply_external_tennis_model(row, external_stats if isinstance(external_stats, dict) else {})

    predictions.sort(key=lambda p: (p.get("start_time") or "", p.get("sport") or "", p.get("player_1") or ""))
    DATA.joinpath("predictions.json").write_text(json.dumps(predictions, indent=2, ensure_ascii=False), encoding="utf-8")
    DATA.joinpath("tennis_forward_status.json").write_text(json.dumps(status, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(status, indent=2))


if __name__ == "__main__":
    main()
