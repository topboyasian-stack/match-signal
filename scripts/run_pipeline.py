"""Authoritative Match Signal pipeline runner with production tennis QC and model v3.2."""
import runpy
import math
import requests
from datetime import datetime, timedelta, timezone

from tennis_total_model import over_probability as v51_total_over_probability, recommend_total_line
from national_youth_womens_games_live import load_context as load_national_youth_context, build_predictions as build_national_youth_predictions, settle_predictions as settle_national_youth_predictions

GENERIC_NAMES = {"", "player 1", "player 2", "tbd", "tba", "unknown", "unknown player", "team 1", "team 2"}
DOUBLES_MARKERS = ("double", "doubles", "mixed", "team")
MIN_TENNIS_CONFIDENCE = 0.52


def athlete_identity(competitor):
    athlete = competitor.get("athlete") or {}
    team = competitor.get("team") or {}
    athlete_id = str(athlete.get("id") or competitor.get("id") or team.get("id") or "")
    name = (athlete.get("displayName") or competitor.get("displayName") or team.get("displayName") or team.get("shortDisplayName") or "").strip()
    return athlete_id, name


def tennis_fixture_quality(event):
    draw_type = str(event.get("draw_type") or "").strip().lower()
    if any(marker in draw_type for marker in DOUBLES_MARKERS):
        return False, "non-singles draw"
    competitors = event.get("competitors", [])
    if len(competitors) != 2:
        return False, "not exactly two competitors"
    names = []
    for competitor in competitors:
        _, name = athlete_identity(competitor)
        lowered = name.lower()
        if lowered in GENERIC_NAMES or len(name) < 3:
            return False, "missing real player name"
        if " / " in name or " & " in name:
            return False, "non-singles competitor"
        names.append(name)
    if names[0].lower() == names[1].lower():
        return False, "duplicate player names"
    return True, None


def canonical_tennis_key(prediction):
    names = sorted([str(prediction.get("player_1", "")).strip().lower(), str(prediction.get("player_2", "")).strip().lower()])
    start = str(prediction.get("start_time") or "")[:16]
    return (start, tuple(names))


def tennis_rank_quality(prediction):
    rankings = prediction.get("rankings") or {}
    return sum(1 for key in ("p1", "p2") if rankings.get(key) not in (None, "", 0))


def dedupe_tennis_predictions(predictions, qc):
    event_groups = {}
    for prediction in predictions:
        if prediction.get("sport") != "tennis":
            continue
        event_id = str(prediction.get("event_id") or "")
        if event_id:
            event_groups.setdefault(event_id, []).append(prediction)

    collapsed = []
    for group in event_groups.values():
        ranked = sorted(group, key=lambda p: (tennis_rank_quality(p), float(p.get("confidence") or 0)), reverse=True)
        collapsed.append(ranked[0])
        qc["deduplicated_matches"] += max(0, len(group) - 1)

    canonical_groups = {}
    for prediction in collapsed:
        canonical_groups.setdefault(canonical_tennis_key(prediction), []).append(prediction)

    kept = []
    for group in canonical_groups.values():
        ranked = sorted(
            group,
            key=lambda p: (
                tennis_rank_quality(p),
                float(p.get("confidence") or 0),
                1 if p.get("league") in {"ATP", "WTA"} else 0,
            ),
            reverse=True,
        )
        winner = ranked[0]
        kept.append(winner)
        removed = ranked[1:]
        if removed:
            qc["deduplicated_matches"] += len(removed)
            if len(qc["deduplicated_examples"]) < 20:
                qc["deduplicated_examples"].append({
                    "match": f"{winner.get('player_1')} vs {winner.get('player_2')}",
                    "kept_tour": winner.get("league"),
                    "removed_tours": [p.get("league") for p in removed],
                })
    return [p for p in predictions if p.get("sport") != "tennis"] + kept


def recent_tennis_form(tour, fetch_scoreboard, flatten_tennis_board, start_date, end_date):
    form = {}
    if end_date < start_date:
        return form
    try:
        board = fetch_scoreboard("tennis", tour.lower(), f"{start_date:%Y%m%d}-{end_date:%Y%m%d}")
        for event in flatten_tennis_board(board):
            if not event.get("status", {}).get("type", {}).get("completed"):
                continue
            valid, _ = tennis_fixture_quality(event)
            if not valid:
                continue
            pair = event.get("competitors", [])[:2]
            if len(pair) != 2:
                continue
            for competitor in pair:
                athlete_id, name = athlete_identity(competitor)
                key = athlete_id or name.lower()
                if not key:
                    continue
                bucket = form.setdefault(key, [])
                bucket.append("W" if competitor.get("winner") else "L")
        result = {}
        for key, results in form.items():
            recent = results[-10:]
            score = sum(r == "W" for r in recent) / len(recent) if recent else 0.5
            result[key] = {"score": score, "record": "".join(recent), "sample": len(recent)}
        return result
    except Exception:
        return {}


def tennis_market_probs(event, american_to_prob, normalise):
    try:
        competition = event.get("competitions", [{}])[0]
        odds = competition.get("odds") or []
        if not odds:
            return None
        market = odds[0]
        ml = market.get("moneyline") or market.get("moneyLine") or {}
        nodes = []
        for side in ("home", "away"):
            node = ml.get(side) or {}
            close = node.get("close") or node.get("open") or {}
            p = american_to_prob(close.get("odds"))
            nodes.append(p)
        if any(p is None for p in nodes):
            return None
        probs = normalise(nodes)
        return {"p1": probs[0], "p2": probs[1], "source": "ESPN market"}
    except (IndexError, TypeError, AttributeError):
        return None


def rank_probability(rank1, rank2):
    if rank1 and rank2:
        edge = math.log((float(rank2) + 5.0) / (float(rank1) + 5.0))
        return 1.0 / (1.0 + math.exp(-1.15 * edge)), 1.0
    if rank1 and not rank2:
        edge = math.log(105.0 / (float(rank1) + 5.0))
        return 1.0 / (1.0 + math.exp(-0.75 * edge)), 0.55
    if rank2 and not rank1:
        edge = math.log((float(rank2) + 5.0) / 105.0)
        return 1.0 / (1.0 + math.exp(-0.75 * edge)), 0.55
    return 0.5, 0.0


def enhanced_tennis_prediction(event, tour, rankings, form_map, base_tennis_prediction, american_to_prob, normalise, history=None):
    pair = event.get("competitors", [])[:2]
    if len(pair) != 2:
        return None
    p1, p2 = pair
    id1, name1 = athlete_identity(p1)
    id2, name2 = athlete_identity(p2)
    if not name1 or not name2:
        return None

    rank1 = rankings.get(id1) or p1.get("rank") or (p1.get("athlete") or {}).get("rank")
    rank2 = rankings.get(id2) or p2.get("rank") or (p2.get("athlete") or {}).get("rank")
    f1 = form_map.get(id1) or form_map.get(name1.lower()) or {"score": 0.5, "record": "", "sample": 0}
    f2 = form_map.get(id2) or form_map.get(name2.lower()) or {"score": 0.5, "record": "", "sample": 0}
    form1, form2 = float(f1.get("score", 0.5)), float(f2.get("score", 0.5))

    rank_p, rank_weight = rank_probability(rank1, rank2)
    form_p = 0.5 + 0.20 * (form1 - form2)
    market = tennis_market_probs(event, american_to_prob, normalise)

    if market:
        probability = 0.65 * market["p1"] + 0.25 * rank_p + 0.10 * form_p
        source = "ESPN market + ranking + recent form"
    elif rank_weight >= 1.0:
        probability = 0.80 * rank_p + 0.20 * form_p
        source = "ATP/WTA ranking + recent form"
    elif rank_weight > 0:
        probability = 0.60 * rank_p + 0.40 * form_p
        source = "partial ranking + recent form"
    else:
        probability = form_p
        source = "recent form only"

    probability = max(0.05, min(0.95, probability))
    # Calibration shrinkage keeps small-data signals from becoming fake certainty.
    probability = 0.5 + 0.92 * (probability - 0.5)
    p1_prob, p2_prob = probability, 1 - probability

    # Convert match probability into a per-set win probability for best-of-three analytics.
    lo, hi = 0.001, 0.999
    for _ in range(70):
        q = (lo + hi) / 2
        match_from_set = 3 * q * q - 2 * q * q * q
        if match_from_set < p1_prob:
            lo = q
        else:
            hi = q
    q = (lo + hi) / 2
    straight1, straight2 = q * q, (1 - q) ** 2
    three_sets = 2 * q * (1 - q)
    expected_sets = 2 + three_sets
    expected_total_games = 20.8 + 6.6 * three_sets

    market_line = None
    try:
        market_node = (event.get("competitions", [{}])[0].get("odds") or [])[0]
        market_line = market_node.get("overUnder")
        if market_line is None:
            total = market_node.get("total") or {}
            for side in ("over", "under"):
                close = (total.get(side) or {}).get("close") or (total.get(side) or {}).get("open") or {}
                if close.get("line"):
                    market_line = float(str(close["line"]).replace("+", ""))
                    break
        if market_line is not None:
            market_line = float(market_line)
    except (IndexError, TypeError, ValueError):
        market_line = None
    target_context = {"sport":"tennis","league":tour,"player_1":name2,"player_2":name1,"start_time":event.get("date"),"probabilities":{"p1":p2_prob,"p2":p1_prob},"rankings":{"p1":rank2,"p2":rank1},"form":{"p1":form2,"p2":form1}}
    total_line = market_line or 22.5
    legacy_over_games = 1 / (1 + math.exp(-(expected_total_games - total_line) / 1.8))
    v51 = None
    if history:
        try:
            # Evaluate the exact SportyBet line when one is available. The model
            # must not cherry-pick a safer line simply because it raises hit rate.
            if market_line is not None:
                v51 = v51_total_over_probability(target_context, history, total_line)
            else:
                recommended = recommend_total_line(target_context, history, minimum_probability=0.60)
                if recommended:
                    total_line = float(recommended["recommended_line"])
                    v51 = recommended
                else:
                    v51 = v51_total_over_probability(target_context, history, total_line)
        except Exception:
            v51 = None
    if v51:
        selected_side = v51.get("recommended_pick") or v51.get("pick") or ("over" if float(v51.get("over", 0.5)) >= 0.5 else "under")
        over_games = float(v51["over"])
        total_model = v51["model"]
        expected_total_games = float(v51["expected_total"])
    else:
        over_games = 1 / (1 + math.exp(-(expected_total_games - total_line) / 1.8))
        selected_side = "over" if over_games >= 0.5 else "under"
        total_model = "V3.2 structural fallback"
    games_margin = (6.2 * q + 5.4 * (1 - q)) - (6.2 * (1 - q) + 5.4 * q)

    ranking_gap = None
    if rank1 and rank2:
        ranking_gap = abs(float(rank1) - float(rank2))
    form_gap = abs(form1 - form2)
    signal_components = sum([
        1 if rank1 else 0,
        1 if rank2 else 0,
        1 if f1.get("sample", 0) >= 3 else 0,
        1 if f2.get("sample", 0) >= 3 else 0,
        1 if market else 0,
    ])

    # ESPN's tennis competitor order is not used as the public player order.
    # Keep the asymmetric model calculation above exactly as computed, then map
    # every player-linked output field to the corrected display/player slots.
    return {
        "sport": "tennis", "league": tour, "event_id": str(event.get("id")), "start_time": event.get("date"),
        "player_1": name2, "player_2": name1, "venue": event.get("venue", {}).get("fullName"),
        "surface": event.get("surface") or "Unknown", "tournament": event.get("tournament_name") or tour,
        "round": event.get("round", {}).get("displayName"),
        "rankings": {"p1": rank2, "p2": rank1, "gap": ranking_gap},
        "form": {"p1": round(form2, 3), "p2": round(form1, 3), "p1_last10": f2.get("record", ""), "p2_last10": f1.get("record", "")},
        "probabilities": {"p1": round(p2_prob, 4), "p2": round(p1_prob, 4)},
        "pick": "p1" if p2_prob >= p1_prob else "p2", "confidence": round(max(p1_prob, p2_prob), 4),
        "analytics": {
            "set_win_prob": {"p1": round(1 - q, 4), "p2": round(q, 4)},
            "straight_sets": {"p1": round(straight2, 4), "p2": round(straight1, 4)},
            "three_sets": round(three_sets, 4), "expected_sets": round(expected_sets, 2),
            "total_games": {"line": total_line, "over": round(over_games, 4), "under": round(1 - over_games, 4), "pick": selected_side, "base_model_over": round(legacy_over_games, 4), "base_model_under": round(1 - legacy_over_games, 4), "source": total_model, "model_version": "5.2", "v51": v51, "line_strategy": "exact SportyBet market line when available; ladder fallback only without market line"},
            "games_handicap": {"estimated_margin_p1": round(-games_margin, 2), "pick": "p1" if games_margin <= 0 else "p2"},
        },
        "model": source,
        "signal_quality": {"components": signal_components, "max_components": 5, "ranking_gap": ranking_gap, "form_gap": round(form_gap, 3), "market_available": bool(market)},
    }


ns = runpy.run_path("scripts/predict_today.py")
infer_tennis_tour = ns["infer_tennis_tour"]
mark_tennis_watch_projection = ns["mark_tennis_watch_projection"]
fetch_scoreboard = ns["fetch_scoreboard"]
flatten_tennis_board = ns["flatten_tennis_board"]
tennis_rankings = ns["tennis_rankings"]
base_tennis_prediction = ns["tennis_prediction"]
football_prediction = ns["football_prediction"]
settle_predictions = ns["settle_predictions"]
attach_sportybet_market_layer = ns["attach_sportybet_market_layer"]
accuracy_summary = ns["accuracy_summary"]
calibrate_prediction = ns["calibrate_prediction"]
calibrate_binary_market = ns["calibrate_binary_market"]
load_json = ns["load_json"]
save_json = ns["save_json"]
DATA = ns["DATA"]
FOOTBALL_LEAGUES = ns["FOOTBALL_LEAGUES"]
TENNIS_LEAGUES = ns["TENNIS_LEAGUES"]
amercan_to_prob = ns["american_to_prob"]
normalise = ns["normalise"]


def fallback_football_events_for_date(league, date):
    """Use resilient public fixture sources when ESPN blocks the runner."""
    if league != "esp.1":
        return []

    # First fallback: football-data.co.uk publishes a free current-season
    # fixtures CSV and is already used elsewhere in Match Signal.
    csv_urls = (
        "https://football-data.co.uk/fixtures.csv",
        "https://www.football-data.co.uk/fixtures.csv",
    )
    for url in csv_urls:
        try:
            response = requests.get(
                url,
                headers={"User-Agent": "MatchSignal/3.0 (+https://github.com/topboyasian-stack/match-signal)"},
                timeout=30,
            )
            response.raise_for_status()
            import csv, io
            rows = []
            for row in csv.DictReader(io.StringIO(response.text.lstrip("\ufeff"))):
                if str(row.get("Div") or "").strip().upper() != "SP1":
                    continue
                raw_date = str(row.get("Date") or "").strip()
                if not raw_date:
                    continue
                try:
                    d = datetime.strptime(raw_date, "%d/%m/%Y").replace(tzinfo=timezone.utc)
                except ValueError:
                    try:
                        d = datetime.strptime(raw_date, "%d/%m/%y").replace(tzinfo=timezone.utc)
                    except ValueError:
                        continue
                if (row.get("Time") or "").strip():
                    try:
                        hh, mm = str(row["Time"]).strip().split(":", 1)
                        d=d.replace(hour=int(hh), minute=int(mm))
                    except Exception:
                        pass
                if d.date() != date:
                    continue
                home=str(row.get("HomeTeam") or "").strip()
                away=str(row.get("AwayTeam") or "").strip()
                if not home or not away:
                    continue
                rows.append({
                    "id": f"football-data|SP1|{d.isoformat()}|{home}|{away}",
                    "date": d.isoformat(),
                    "competitions": [{
                        "competitors": [
                            {"homeAway": "home", "team": {"displayName": home}},
                            {"homeAway": "away", "team": {"displayName": away}},
                        ]
                    }],
                })
            if rows:
                return rows
        except Exception:
            continue

    # Second fallback: SofaScore daily schedule.
    url = f"https://api.sofascore.com/api/v1/sport/football/scheduled-events/{date:%Y-%m-%d}"
    response = requests.get(
        url,
        headers={"User-Agent": "MatchSignal/3.0 (+https://github.com/topboyasian-stack/match-signal)"},
        timeout=30,
    )
    response.raise_for_status()
    payload = response.json()
    events = []
    for item in payload.get("events", []):
        tournament = item.get("tournament") or {}
        unique = tournament.get("uniqueTournament") or {}
        if unique.get("id") != 8 and str(unique.get("slug") or "").lower() != "laliga":
            continue
        status = (item.get("status") or {}).get("type")
        if status in {"finished", "canceled", "postponed"}:
            continue
        timestamp = item.get("startTimestamp")
        home = (item.get("homeTeam") or {}).get("name")
        away = (item.get("awayTeam") or {}).get("name")
        event_id = item.get("id")
        if not timestamp or not home or not away or not event_id:
            continue
        start_time = datetime.fromtimestamp(float(timestamp), tz=timezone.utc)
        events.append({
            "id": f"sofa|{event_id}",
            "date": start_time.isoformat(),
            "competitions": [{
                "competitors": [
                    {"homeAway": "home", "team": {"displayName": home}},
                    {"homeAway": "away", "team": {"displayName": away}},
                ]
            }],
        })
    return events

def fetch_current_predictions(history=None, include_watch=True):
    predictions, errors = [], []
    qc = {
        "rejected_total": 0,
        "rejected_by_reason": {},
        "rejected_by_tour": {},
        "deduplicated_matches": 0,
        "deduplicated_examples": [],
        "filtered_low_confidence": 0,
        "filtered_low_confidence_examples": [],
        "fallback_by_league": {},
    }

    def reject(tour, reason):
        qc["rejected_total"] += 1
        qc["rejected_by_reason"][reason] = qc["rejected_by_reason"].get(reason, 0) + 1
        bucket = qc["rejected_by_tour"].setdefault(tour, {})
        bucket[reason] = bucket.get(reason, 0) + 1

    # Football uses an extended 22-day planning window so the production
    # desk can calculate the next scheduled round across international breaks.
    today = datetime.now(timezone.utc).date()
    football_end = today + timedelta(days=21)
    for label, league in FOOTBALL_LEAGUES.items():
        seen_events = set()
        for day_offset in range(22):
            date = today + timedelta(days=day_offset)
            try:
                board = fetch_scoreboard("soccer", league, date.strftime("%Y%m%d"))
            except Exception as exc:
                if league == "esp.1":
                    try:
                        board = {"events": fallback_football_events_for_date(league, date)}
                        qc["fallback_by_league"][label] = qc["fallback_by_league"].get(label, 0) + 1
                    except Exception as fallback_exc:
                        errors.append(f"football:{label}:{date.isoformat()}:{exc}; fallback:{fallback_exc}")
                        continue
                else:
                    errors.append(f"football:{label}:{date.isoformat()}:{exc}")
                    continue
            for event in board.get("events", []):
                event_id = str(event.get("id") or "")
                if event_id and event_id in seen_events:
                    continue
                if event_id:
                    seen_events.add(event_id)
                if event.get("status", {}).get("type", {}).get("completed"):
                    continue
                prediction = football_prediction(event, label)
                if prediction:
                    predictions.append(prediction)

    tennis_end = today + timedelta(days=7)
    form_start = today - timedelta(days=60)
    rankings_by_tour = {tour: tennis_rankings(tour) for tour in TENNIS_LEAGUES}
    form_by_tour = {
        tour: recent_tennis_form(tour, fetch_scoreboard, flatten_tennis_board, form_start, today - timedelta(days=1))
        for tour in TENNIS_LEAGUES
    }
    for source_tour in TENNIS_LEAGUES:
        try:
            board = fetch_scoreboard("tennis", source_tour.lower(), f"{today:%Y%m%d}-{tennis_end:%Y%m%d}")
            accepted = 0
            for event in flatten_tennis_board(board):
                if event.get("status", {}).get("type", {}).get("completed"):
                    continue
                valid, reason = tennis_fixture_quality(event)
                if not valid:
                    reject(source_tour, reason)
                    continue
                tour = infer_tennis_tour(event, source_tour, rankings_by_tour)
                rankings = rankings_by_tour.get(tour, {})
                form_map = form_by_tour.get(tour, {})
                prediction = enhanced_tennis_prediction(event, tour, rankings, form_map, base_tennis_prediction, amercan_to_prob, normalise, history=history)
                if not prediction:
                    reject(tour, "prediction construction failed")
                    continue

                # ATP is the only calibrated tennis model. WTA fixtures still
                # receive an explicit ranking/form forecast, but they remain
                # paper research rows and can never enter Qualified Best.
                if tour == "WTA":
                    mark_tennis_watch_projection(
                        prediction,
                        "TENNIS_WTA_RESEARCH_ONLY_NOT_QUALIFIED",
                        "wta_ranking_form_research_baseline",
                    )
                    predictions.append(prediction)
                    accepted += 1
                    continue

                confidence = float(prediction.get("confidence") or 0)
                quality = prediction.get("signal_quality", {}).get("components", 0)
                threshold = 0.52 if quality >= 3 else 0.55
                if confidence < threshold:
                    qc["filtered_low_confidence"] += 1
                    if len(qc["filtered_low_confidence_examples"]) < 20:
                        qc["filtered_low_confidence_examples"].append({
                            "match": f"{prediction.get('player_1')} vs {prediction.get('player_2')}",
                            "tour": tour,
                            "confidence": round(confidence, 4),
                            "signal_components": quality,
                        })
                    if include_watch:
                        mark_tennis_watch_projection(
                            prediction,
                            "TENNIS_LOW_CONFIDENCE_WATCH_NOT_QUALIFIED",
                            "low_confidence_tennis_watch",
                        )
                        predictions.append(prediction)
                        accepted += 1
                    continue
                prediction.setdefault("prediction_status", "qualified_candidate")
                prediction.setdefault("projection_tier", "deep_model")
                prediction.setdefault("evidence_depth", "ranking_form_market_recent_form")
                prediction.setdefault("qualification_status", "candidate")
                prediction["paper_only"] = True
                predictions.append(prediction)
                accepted += 1
            if accepted == 0:
                errors.append(f"tennis:{source_tour}:no singles forecasts in next 7 days")
        except Exception as exc:
            errors.append(f"tennis:{source_tour}:{exc}")

    predictions = dedupe_tennis_predictions(predictions, qc)
    predictions.sort(key=lambda p: (p.get("start_time") or "", p["sport"], p["player_1"]))
    return predictions, errors, qc


def main():
    print("Match Signal V5.1 — analytical Football + Tennis pipeline with calibrated tennis signals")
    history_path = DATA / "prediction_history.json"
    accuracy_path = DATA / "accuracy.json"
    history = load_json(history_path, [])
    history = settle_predictions(history)
    # This is the production entry point used by scoped_pipeline.py; do not
    # rely on predict_today.py's __main__ block, because run_pipeline imports
    # its functions and calls fetch_current_predictions() directly.
    youth_context = load_national_youth_context(DATA / "national_youth_womens_games_2026_research.json")
    history = settle_national_youth_predictions(history, youth_context)
    predictions, errors, qc = fetch_current_predictions(history=history)
    youth_predictions = build_national_youth_predictions(youth_context)
    predictions.extend(youth_predictions)
    sportybet_market_status = attach_sportybet_market_layer(predictions)

    # Some ESPN tennis scoreboard responses contain a broad event grouping.
    # When a matched SportyBet fixture explicitly identifies its tour, use that
    # provider metadata to correct the label. This also repairs legacy ATP labels
    # on WTA-only tournament fixtures without changing their forecast values.
    for prediction in predictions:
        if str(prediction.get("sport") or "").lower() != "tennis":
            continue
        snapshot = prediction.get("sportybet_market_snapshot") or {}
        market_league = str(snapshot.get("league") or "").lower()
        if "wta" in market_league or "women" in market_league or "ladies" in market_league:
            prediction["league"] = "WTA"
            mark_tennis_watch_projection(
                prediction,
                "TENNIS_WTA_RESEARCH_ONLY_NOT_QUALIFIED",
                "wta_ranking_form_market_identity_research",
            )
        elif "atp" in market_league or "men singles" in market_league or "men's singles" in market_league:
            prediction["league"] = "ATP"

    # V5 historical calibration is applied only after settlement and before
    # publication. This keeps the current event out of its own calibration fit.
    calibration_now = datetime.now(timezone.utc)
    for prediction in predictions:
        if prediction.get("sport") == "tennis" and not prediction.get("research_only") and str(prediction.get("league") or "") == "ATP" and (prediction.get("analytics") or {}).get("total_games", {}).get("pick") in {"over", "under"}:
            total = prediction["analytics"]["total_games"]
            raw_over = float(total.get("over") or 0.5)
            raw_under = float(total.get("under") or (1.0 - raw_over))
            raw_pick = "over" if raw_over >= raw_under else "under"
            raw_selected = raw_over if raw_pick == "over" else raw_under
            calibrated_selected, diagnostics = calibrate_binary_market(
                prediction, raw_selected, history, "tennis:total_games", calibration_now
            )
            calibrated_over = calibrated_selected if raw_pick == "over" else 1.0 - calibrated_selected
            calibrated_under = 1.0 - calibrated_over
            total["raw_over"] = round(raw_over, 4)
            total["raw_under"] = round(raw_under, 4)
            total["calibrated_over"] = round(calibrated_over, 4)
            total["calibrated_under"] = round(calibrated_under, 4)
            total["over"] = round(calibrated_over, 4)
            total["under"] = round(calibrated_under, 4)
            total["pick"] = "over" if calibrated_over >= calibrated_under else "under"
            prediction["raw_confidence"] = round(raw_selected, 4)
            prediction["calibrated_confidence"] = round(max(calibrated_over, calibrated_under), 4)
            prediction["calibration"] = {"market": "tennis:total_games", **diagnostics}
            prediction["model_version"] = "5.0 historical-calibrated"
        elif not prediction.get("research_only"):
            # Do not calibrate youth research rows against senior football history.
            calibrate_prediction(prediction, history, calibration_now)
    now = calibration_now.isoformat()
    for prediction in predictions:
        prediction["calculated_at"] = now
    existing_ids = {p.get("event_id") for p in history if not p.get("settled")}
    for prediction in predictions:
        if prediction["event_id"] not in existing_ids:
            history.append(prediction.copy())
    history = history[-2500:]
    summary = accuracy_summary(history)
    save_json(DATA / "predictions.json", predictions)
    save_json(history_path, history)
    save_json(accuracy_path, {"updated_at": now, "summary": summary, "recent_settled": [p for p in history if p.get("settled")][-50:]})
    save_json(DATA / "pipeline_status.json", {
        "updated_at": now,
        "prediction_count": len(predictions),
        "football_count": sum(p.get("sport") == "football" for p in predictions),
        "tennis_count": sum(p.get("sport") == "tennis" for p in predictions),
        "errors": errors,
        "quality_control": qc,
        "market_data": sportybet_market_status,
        "national_youth_womens_games": youth_context.get("source_status", {}),
        "data_source": "ESPN public scoreboards + ESPN ATP/WTA rankings + recent 60-day results + SportyBet NG live market layer + isolated NYWFG U18 research feed",
        "free_server_cost": True,
        "model_version": "3.2 calibrated tennis signals + fixture QC + isolated NYWFG U18 research lane",
    })
    print(f"Predictions: {len(predictions)} | Football: {sum(p.get('sport') == 'football' for p in predictions)} | Tennis: {sum(p.get('sport') == 'tennis' for p in predictions)} | Settled: {summary['settled']} | QC rejected: {qc['rejected_total']} | Low-confidence filtered: {qc['filtered_low_confidence']} | Deduplicated: {qc['deduplicated_matches']}")
    for error in errors:
        print(" -", error)


if __name__ == "__main__":
    main()
