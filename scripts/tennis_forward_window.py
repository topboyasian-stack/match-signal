"""Extend tennis fixture discovery beyond the daily 7-day board.

The production forward window collects ATP and WTA singles independently. ATP
uses the active prequential model; WTA remains research-only until its own model
passes calibration. This companion step looks 14 days ahead so upcoming tour
events remain visible beyond the original 7-day window. It never fabricates
fixtures and never adds doubles or placeholder players.
"""
from __future__ import annotations

import json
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

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def load(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def main() -> None:
    today = datetime.now(timezone.utc).date()
    end = today + timedelta(days=14)
    form_start = today - timedelta(days=60)
    predictions = load(DATA / "predictions.json", [])
    if not isinstance(predictions, list):
        predictions = []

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

    predictions.sort(key=lambda p: (p.get("start_time") or "", p.get("sport") or "", p.get("player_1") or ""))
    DATA.joinpath("predictions.json").write_text(json.dumps(predictions, indent=2, ensure_ascii=False), encoding="utf-8")
    DATA.joinpath("tennis_forward_status.json").write_text(json.dumps(status, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(status, indent=2))


if __name__ == "__main__":
    main()
