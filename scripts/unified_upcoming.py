#!/usr/bin/env python3
"""Build the unified Match Signal upcoming/prediction board.

Fresh Virtual snapshot synchronization is a publication dependency.

Every supported engine contributes its forward window to one chronological
surface. Existing evidence controls confidence/status, but it does not decide
whether an event is visible. Collector-recovery runs rebuild from the latest committed
participant lifecycle, settlement status, and model-evaluation inputs; stale evidence
must never be disguised as a current qualified pick.

Core Football/Tennis use their published model probabilities.
PDL/Eredivisie/Saudi and other experimental rows use their own published
paper predictions.
Darts-X/Table Tennis-X use their isolated research projections.
Virtual/eFootball uses the same chronological O/U model family used by the
Virtual Lab evaluator (Poisson + product prior + eFootball shape + participant
recurrence) when enough history exists, with a clearly labelled baseline tier
when history is sparse.

No bookmaker probability is presented as the independent model output.
Paper-only throughout.

The scheduled board refresh regenerates recent eFootball learning evidence; keep
that refresh behind regression checks and preserve the strict quality gates.

# Recovery runs must re-publish after workflow trigger-boundary regression fixes.
"""
from __future__ import annotations
import json, math
from collections import defaultdict
from datetime import datetime, timedelta, timezone
import re
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/"data"
OUTPUT=DATA/"unified_upcoming.json"
NOW=datetime.now(timezone.utc)
HORIZON=NOW+timedelta(days=7)
EFOOTBALL_PRODUCT_MIN_HIT_RATE=0.65
EFOOTBALL_DIRECTION_MIN_HOLDOUT_ROWS=30
EFOOTBALL_DIRECTION_MIN_RECENT_ROWS=30
EFOOTBALL_DIRECTION_MIN_HIT_RATE=0.65
EFOOTBALL_DIRECTION_RECENT_WINDOW=50
SETTLED_DESK_RETENTION_HOURS=2
VIRTUAL_PARTICIPANT_INPUT_MAX_AGE_MINUTES=30
EFOOTBALL_DESK_LEARNING_MIN_CALIBRATION_N=30
EFOOTBALL_RECENT_WINDOW_MIN_N=30
EFOOTBALL_RECENT_MIN_HIT_RATE=0.55
EFOOTBALL_RECENT_MAX_BRIER=0.25
# Match the learner's declared exact_selection_min_predictions policy.
EFOOTBALL_DESK_EXACT_MIN_N=20
# Forecasts outside this near-term window stay visible as research, not as
# currently qualified virtual picks. This matches the compact eFootball lane.
QUALIFIED_VIRTUAL_KICKOFF_WINDOW_MINUTES=60
QUALIFIED_VIRTUAL_STATUSES={
    "BETTING_QUALIFIED_PAPER",
    "BETTING_QUALIFIED_PAPER_BOOTSTRAP",
    "BETTING_QUALIFIED_PAPER_DIRECTIONAL",
}
EFOOTBALL_DESK_LEARNING_PATH="efootball_desk_learning.json"
# A high Under line can look almost certain from the Poisson tail even when the
# exact line/direction has too little out-of-sample evidence. Keep it visible as
# research, but do not qualify VFootball Under 7.5+ without its own evidence.
VFOOTBALL_HIGH_UNDER_MIN_OOS_LINE=7.5
VFOOTBALL_HIGH_UNDER_MIN_OOS_N=30
VFOOTBALL_HIGH_UNDER_MIN_OOS_HIT_RATE=0.65
MAX_LIVE_AGE_HOURS={"football":4.0,"tennis":8.0,"virtual":2.0}
DESK_FILTER_STATS={
    "past_kickoff_rows_hidden":0,
    "stale_live_flags_hidden":0,
    "expired_settled_rows_hidden":0,
    "virtual_market_rows_held_for_kickoff_window":0,
    "virtual_rows_held_for_stale_participant_history":0,
    "virtual_rows_held_for_recent_product_drawdown":0,
}

def load(name, default):
    try:
        value=json.loads((DATA/name).read_text(encoding="utf-8"))
        return value
    except Exception:
        return default

def dt(v):
    if not v:return None
    try:
        x=datetime.fromisoformat(str(v).replace("Z","+00:00"))
        return x if x.tzinfo else x.replace(tzinfo=timezone.utc)
    except Exception:return None

def virtual_participant_data_freshness(lifecycle, collector_status, model_evaluation, now=NOW):
    """Require fresh participant lifecycle, settlement collector and walk-forward model inputs."""
    lifecycle = lifecycle if isinstance(lifecycle, dict) else {}
    collector_status = collector_status if isinstance(collector_status, dict) else {}
    model_evaluation = model_evaluation if isinstance(model_evaluation, dict) else {}
    stamps = {
        "participant_lifecycle": dt(lifecycle.get("generated_at")),
        "collector_status": dt(collector_status.get("updated_at")),
        "model_evaluation": dt(model_evaluation.get("generated_at")),
    }
    missing = [name for name, stamp in stamps.items() if stamp is None]
    future = [name for name, stamp in stamps.items()
              if stamp is not None and stamp > now + timedelta(minutes=2)]
    ages = {name: max(0.0, (now - stamp).total_seconds() / 60.0)
            for name, stamp in stamps.items() if stamp is not None}
    max_age = max(ages.values()) if ages else None
    stale = [name for name, age in ages.items() if age > VIRTUAL_PARTICIPANT_INPUT_MAX_AGE_MINUTES]
    fresh = not missing and not future and not stale
    reason = None
    if missing:
        reason = "missing freshness timestamp: " + ", ".join(missing)
    elif future:
        reason = "future-dated input timestamp: " + ", ".join(future)
    elif stale:
        reason = "input older than 30 minutes: " + ", ".join(stale)
    return fresh, {
        "fresh": fresh,
        "max_age_minutes": round(max_age, 1) if max_age is not None else None,
        "max_age_minutes_allowed": VIRTUAL_PARTICIPANT_INPUT_MAX_AGE_MINUTES,
        "input_age_minutes": {name: round(age, 1) for name, age in ages.items()},
        "participant_lifecycle_generated_at": lifecycle.get("generated_at"),
        "collector_status_updated_at": collector_status.get("updated_at"),
        "model_evaluation_generated_at": model_evaluation.get("generated_at"),
        "reason": reason,
    }

def apply_virtual_participant_history_freshness_gate(qualification_status, participant_history_fresh):
    """Stale participant/settlement/model inputs are never a current eFootball recommendation."""
    if not participant_history_fresh:
        return "PARTICIPANT_HISTORY_STALE"
    return str(qualification_status or "")

def num(v):
    try:
        x=float(v)
        return x if math.isfinite(x) else None
    except (TypeError,ValueError):return None

def ts(v):
    """Return a timezone-aware timestamp for chronological model filtering."""
    parsed=dt(v)
    return parsed.timestamp() if parsed is not None else float("inf")

def apply_virtual_kickoff_window_gate(qualification_status, start, now=NOW):
    """Keep a virtual pick research-only until it is within 60 minutes of kickoff."""
    status=str(qualification_status or "")
    if status not in QUALIFIED_VIRTUAL_STATUSES:
        return status
    kickoff=dt(start)
    if kickoff is None or kickoff <= now or kickoff > now + timedelta(minutes=QUALIFIED_VIRTUAL_KICKOFF_WINDOW_MINUTES):
        return "KICKOFF_WINDOW_PENDING"
    return status

def virtual_kickoff_window_minutes(start, now=NOW):
    """Return minutes until kickoff, or None when the source time is invalid."""
    kickoff=dt(start)
    return round((kickoff-now).total_seconds()/60,1) if kickoff else None

def clamp(p):
    return max(.0005,min(.9995,float(p)))

def calibrate_desk_probability(raw_probability, line, side, product_report):
    """Apply only a sufficiently supported correction for this product/line/side."""
    report=product_report if isinstance(product_report,dict) else {}
    exact_profiles=report.get("exact_selection") or {}
    exact_key=f"{float(line):g}|{side}"
    exact_profile=exact_profiles.get(exact_key,{})
    exact_n=int(exact_profile.get("n") or 0)
    if exact_n>=EFOOTBALL_DESK_EXACT_MIN_N:
        # New learner reports calculate this residual against raw scores. An older
        # report falls back to its legacy offset only until the raw-scale report lands.
        offset=num(exact_profile.get("raw_calibration_offset"))
        if offset is None:
            offset=num(exact_profile.get("calibration_offset"))
        weight=num(exact_profile.get("calibration_weight"))
        if offset is not None and weight is not None:
            return clamp(raw_probability + offset*weight), "EXACT_LINE_DIRECTION", exact_profile

    calibration=report.get("raw_probability_calibration")
    if not isinstance(calibration,dict):
        # Backward compatibility for a report generated by the previous learner version.
        calibration=report.get("calibration") or {}
    bucket_key=str(min(0.95,max(0.50,(math.floor((float(raw_probability)+1e-9)/0.05)*0.05)))).rstrip("0").rstrip(".")
    bucket=(calibration.get("buckets") or {}).get(bucket_key,{})
    if bool(calibration.get("active")) and int(bucket.get("n") or 0)>=EFOOTBALL_DESK_LEARNING_MIN_CALIBRATION_N:
        offset=num(bucket.get("calibration_offset"))
        weight=num(bucket.get("calibration_weight"))
        if offset is not None and weight is not None:
            return clamp(raw_probability + offset*weight), "PROBABILITY_BUCKET", bucket
    return clamp(raw_probability), "NONE", exact_profile

def exact_line_direction_oos(eval_art, product, line, side):
    """Return exact product/side/line OOS metrics from the nested evaluation artifact."""
    side_key="o" if str(side).lower()=="over" else "u"
    try:
        numeric_line=float(line)
        line_key=f"{side_key}{numeric_line:g}"
        numeric_line_key=f"{numeric_line:g}"
    except (TypeError,ValueError):
        return {"n":0,"hit_rate":None,"brier":None,"variant":None}
    # The legacy by_product_selection table is aggregated by side only.
    # Qualification needs the exact product + side + line, so consume the
    # dedicated selection-line table generated by the chronological evaluator.
    product_rows=((eval_art.get("by_product_selection_line") or {}).get(str(product)) or {})
    selection_rows=product_rows.get(line_key) if isinstance(product_rows,dict) else None
    if not isinstance(selection_rows,dict):
        # Compatibility with older artifacts that already used keys like o4.5/u4.5.
        legacy_rows=((eval_art.get("by_product_selection") or {}).get(str(product)) or {})
        selection_rows=legacy_rows.get(line_key) if isinstance(legacy_rows,dict) else None
    participant_enabled=bool((eval_art.get("participant_feature_gate") or {}).get("pass"))
    selected_variant=select_validated_virtual_model_variant(
        eval_art, str(product), participant_enabled=participant_enabled
    )
    if not isinstance(selection_rows,dict):
        return {"n":0,"hit_rate":None,"brier":None,"variant":None}
    # The key includes both side and line (for example, u7.5). Some evaluator
    # versions place an additional numeric-line nesting below it; accept both
    # shapes, but never borrow evidence from a neighboring line.
    variants=("participant_model","poisson_prior","poisson","efootball_shape")
    if any(isinstance(selection_rows.get(name),dict) for name in variants):
        record=selection_rows
    elif any(k in selection_rows for k in ("n","brier","log_loss","hit_rate")):
        record=selection_rows
    else:
        record=selection_rows.get(numeric_line_key)
        if record is None:
            record=selection_rows.get(str(numeric_line))
    if not isinstance(record,dict):
        return {"n":0,"hit_rate":None,"brier":None,"variant":None}
    # Evidence used to qualify a line must come from the same model family as
    # the production probability. Never let a disabled participant overlay grant
    # directional eligibility to a different (Poisson) forecast.
    stats=record.get(selected_variant)
    if isinstance(stats,dict):
        try:
            return {
                "n":int(stats.get("n") or 0),
                "hit_rate":num(stats.get("hit_rate")),
                "brier":num(stats.get("brier")),
                "variant":selected_variant,
            }
        except (TypeError,ValueError):
            pass
    return {"n":0,"hit_rate":None,"brier":None,"variant":selected_variant}


def prospective_poisson_shadow_decision(components, product, side):
    """Explain whether a target-line-excluded current-market Poisson shadow is usable.

    Historical lambda fallbacks, incomplete O/U quotes, and missing independent
    ladder fits remain visible as rejection reasons. This remains paper-only.
    """
    product_key = str(product or "").strip().lower()
    if product_key not in {"efootball_gt", "efootball_adriatic"}:
        return None, None, "product_out_of_scope"
    side_key = str(side or "").strip().lower()
    if side_key not in {"over", "under"}:
        return None, None, "invalid_side"
    if not isinstance(components, dict):
        return None, None, "missing_validated_components"
    side_components = components.get(side_key)
    if not isinstance(side_components, dict):
        return None, None, "missing_side_components"
    fit = side_components.get("lambda_fit")
    if not isinstance(fit, dict):
        return None, None, "missing_lambda_fit_metadata"
    fit_source = str(fit.get("source") or "")
    if fit_source != "current_market_ladder_leave_one_line_out":
        source_reasons = {
            "historical_product_lambda_fallback": "historical_product_fallback_rejected",
            "default_product_lambda_fallback": "default_product_fallback_rejected",
            "no_independent_ladder_fit": "insufficient_independent_ladder_fit",
        }
        return None, None, source_reasons.get(fit_source, "fit_source_not_validated")
    if fit.get("target_line_excluded") is not True:
        return None, None, "target_line_not_excluded"
    over_probability = num(side_components.get("poisson_over_probability"))
    if over_probability is None:
        return None, None, "missing_poisson_over_probability"
    if not 0.0 <= over_probability <= 1.0:
        return None, None, "invalid_poisson_over_probability"
    selected_probability = over_probability if side_key == "over" else 1.0 - over_probability
    return clamp(selected_probability), "current_market_ladder_leave_one_line_out", "eligible_leave_one_line_out_fit"


def prospective_poisson_shadow_probability(components, product, side):
    """Compatibility wrapper; return only probability and source for existing callers."""
    probability, source, _reason = prospective_poisson_shadow_decision(components, product, side)
    return probability, source


def prospective_poisson_shadow_coverage(rows):
    """Summarize why upcoming eFootball rows do or do not carry a prospective shadow."""
    report = {}
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        product = str(row.get("product") or "").strip().lower()
        if product not in {"efootball_gt", "efootball_adriatic"}:
            continue
        group = report.setdefault(product, {
            "efootball_rows": 0,
            "unique_events": set(),
            "rows_with_valid_shadow": 0,
            "unique_events_with_valid_shadow": set(),
            "rejection_reason_counts": {},
            "lambda_fit_source_counts_by_side": {},
        })
        group["efootball_rows"] += 1
        event_id = str(row.get("event_id") or "")
        if event_id:
            group["unique_events"].add(event_id)
        probability = num(row.get("poisson_shadow_probability"))
        if probability is not None and 0.0 <= probability <= 1.0:
            group["rows_with_valid_shadow"] += 1
            if event_id:
                group["unique_events_with_valid_shadow"].add(event_id)
        reason = str(row.get("poisson_shadow_reason") or (
            "eligible_leave_one_line_out_fit" if probability is not None
            else "shadow_reason_not_recorded"
        ))
        reason_counts = group["rejection_reason_counts"]
        reason_counts[reason] = reason_counts.get(reason, 0) + 1
        components = row.get("validated_model_components")
        if isinstance(components, dict):
            for side in ("over", "under"):
                side_row = components.get(side)
                if not isinstance(side_row, dict):
                    continue
                fit = side_row.get("lambda_fit")
                source = (
                    str(fit.get("source") or "missing_lambda_fit_metadata")
                    if isinstance(fit, dict) else "missing_lambda_fit_metadata"
                )
                side_counts = group["lambda_fit_source_counts_by_side"].setdefault(side, {})
                side_counts[source] = side_counts.get(source, 0) + 1
    for group in report.values():
        group["unique_events"] = len(group["unique_events"])
        group["unique_events_with_valid_shadow"] = len(group["unique_events_with_valid_shadow"])
        group["mode"] = "PAPER_SHADOW_ONLY"
        group["qualification_or_prediction_changes_applied"] = False
    return report


def virtual_market_line(market):
    """Parse a current SportyBet O/U total line without inventing neighboring lines."""
    line=num((market or {}).get("line"))
    if line is not None:
        return line
    spec=str((market or {}).get("specifier") or (market or {}).get("specifiers") or "")
    lowered=spec.lower()
    for key in ("total=","line="):
        if key not in lowered:
            continue
        value=spec[lowered.index(key)+len(key):]
        for sep in ("&",",",";","|"):
            value=value.split(sep,1)[0]
        parsed=num(value)
        if parsed is not None:
            return parsed
    return None


def virtual_market_over_probability(market):
    """Return (line, de-vigged over probability) only for a complete two-sided total."""
    market=market if isinstance(market,dict) else {}
    name=str(market.get("name") or "").lower()
    mid=str(market.get("id") or "")
    if mid not in {"18","189"} and "total" not in name and "over/under" not in name:
        return None
    line=virtual_market_line(market)
    if line is None:
        return None
    outcomes=market.get("outcomes") or []
    over_odds=next((num(o.get("odds")) for o in outcomes
        if str(o.get("name") or "").lower().startswith("over")
        and num(o.get("odds")) is not None and num(o.get("odds"))>1),None)
    under_odds=next((num(o.get("odds")) for o in outcomes
        if str(o.get("name") or "").lower().startswith("under")
        and num(o.get("odds")) is not None and num(o.get("odds"))>1),None)
    if over_odds is None or under_odds is None:
        return None
    inv_over,inv_under=1.0/over_odds,1.0/under_odds
    total=inv_over+inv_under
    if not math.isfinite(total) or total<=0:
        return None
    return float(line),clamp(inv_over/total)


def virtual_market_ladder_points(event):
    """Deduplicate same-line quotes and return the complete current O/U price ladder."""
    grouped={}
    for market in (event or {}).get("markets") or []:
        point=virtual_market_over_probability(market)
        if point is None:
            continue
        line,probability=point
        grouped.setdefault(float(line),[]).append(float(probability))
    return [
        (line,sum(values)/len(values))
        for line,values in sorted(grouped.items())
        if values
    ]


def fit_virtual_target_lambda(ladder_points,target_line,fit_lambda,fallback_lambda=None):
    """Fit the Poisson anchor to other market lines, leaving the priced line out."""
    try:
        target=float(target_line)
    except (TypeError,ValueError):
        target=float("nan")
    other=[
        (float(line),float(prob))
        for line,prob in (ladder_points or [])
        if math.isfinite(float(line)) and math.isfinite(float(prob))
        and math.isfinite(target) and abs(float(line)-target)>1e-9
    ]
    if len(other)>=2 and callable(fit_lambda):
        try:
            fitted=fit_lambda(other)
        except Exception:
            fitted=None
        if fitted is not None and math.isfinite(float(fitted)) and float(fitted)>0:
            return float(fitted),{
                "source":"current_market_ladder_leave_one_line_out",
                "fit_points":len(other),
                "target_line_excluded":True,
            }
    if fallback_lambda is not None:
        try:
            fallback=float(fallback_lambda)
            if math.isfinite(fallback) and fallback>0:
                return fallback,{
                    "source":"historical_product_lambda_fallback",
                    "fit_points":len(other),
                    "target_line_excluded":True,
                }
        except (TypeError,ValueError):
            pass
    return None,{
        "source":"no_independent_ladder_fit",
        "fit_points":len(other),
        "target_line_excluded":True,
    }


def select_validated_virtual_model_variant(eval_art,product,participant_enabled=False):
    """Select a model variant from untouched product holdout metrics, not hard-coded preference."""
    eval_art=eval_art if isinstance(eval_art,dict) else {}
    by_product=(eval_art.get("by_product") or {}).get(str(product)) or {}
    holdout=(eval_art.get("holdout_metrics") or {})
    minimum_product_n=300
    variants=("poisson","poisson_prior","efootball_shape")

    def metrics_passes(candidate,market,min_n):
        if not isinstance(candidate,dict) or not isinstance(market,dict):
            return False
        try:
            n=int(candidate.get("n") or 0)
            brier=float(candidate["brier"]); log_loss=float(candidate["log_loss"]); ece=float(candidate["ece"])
            market_brier=float(market["brier"]); market_loss=float(market["log_loss"]); market_ece=float(market["ece"])
        except (KeyError,TypeError,ValueError):
            return False
        if not all(math.isfinite(v) for v in (brier,log_loss,ece,market_brier,market_loss,market_ece)):
            return False
        return n>=min_n and brier<market_brier and log_loss<market_loss and ece<=market_ece+0.02

    product_market=by_product.get("market") if isinstance(by_product,dict) else None
    product_candidates=[
        (name,by_product.get(name))
        for name in variants
        if metrics_passes(by_product.get(name),product_market,minimum_product_n)
    ] if isinstance(by_product,dict) else []
    if product_candidates:
        chosen_name,chosen_metrics=min(
            product_candidates,
            key=lambda item:(float(item[1]["brier"]),float(item[1]["log_loss"]))
        )
        chosen_baseline=chosen_metrics
    else:
        market=holdout.get("market")
        fallback_candidates=[
            (name,holdout.get(name))
            for name in variants
            if metrics_passes(holdout.get(name),market,30)
        ]
        if fallback_candidates:
            chosen_name,chosen_baseline=min(
                fallback_candidates,
                key=lambda item:(float(item[1]["brier"]),float(item[1]["log_loss"]))
            )
        else:
            chosen_name,chosen_baseline="poisson",None

    if participant_enabled:
        participant_metrics=by_product.get("participant_model") if isinstance(by_product,dict) else None
        participant_market=product_market
        if participant_metrics is None:
            participant_metrics=holdout.get("participant_model")
            participant_market=holdout.get("market")
        minimum_n=minimum_product_n if participant_market is product_market and participant_market is not None else 30
        # It must improve on the chosen base model on this same product/scope too.
        participant_passes=metrics_passes(participant_metrics,participant_market,minimum_n)
        if participant_passes and isinstance(chosen_baseline,dict):
            try:
                participant_passes=(
                    float(participant_metrics["brier"])<float(chosen_baseline["brier"])
                    and float(participant_metrics["log_loss"])<float(chosen_baseline["log_loss"])
                    and float(participant_metrics["ece"])<=float(chosen_baseline["ece"])+0.02
                )
            except (KeyError,TypeError,ValueError):
                participant_passes=False
        if participant_passes:
            return "participant_model"
    return chosen_name


def virtual_model_side_probability(result,variant,side):
    """Convert the chosen model's over probability to the requested O/U side."""
    indices={"poisson":1,"poisson_prior":2,"efootball_shape":6,"participant_model":4}
    index=indices.get(str(variant))
    if index is None or not isinstance(result,(tuple,list)) or len(result)<=index:
        return None
    try:
        over_probability=float(result[index])
    except (TypeError,ValueError):
        return None
    if not math.isfinite(over_probability):
        return None
    over_probability=max(0.0005,min(0.9995,over_probability))
    if str(side).lower().startswith("under"):
        return max(0.0005,min(0.9995,1.0-over_probability))
    return over_probability


def virtual_live_event_context(event, start, product, competition, home, away, line, current_lambda):
    """Build an in-flight prediction context without pretending it has settled rows.

    The target row is supplied separately to the walk-forward probability function;
    this context holds only event identity, timestamp, participants and the lambda
    fitted from non-target current market lines.
    """
    return {
        "key": f"desk|{(event or {}).get('event_id')}|{line}",
        "event_id": str((event or {}).get("event_id") or ""),
        "timestamp": start.isoformat(),
        "product": product,
        "competition": competition,
        "home": home,
        "away": away,
        "rows": [],
        "total": None,
        "lambda": current_lambda,
    }


def live_age_limit_hours(row):
    sport=str((row or {}).get("sport") or "").lower()
    product=str((row or {}).get("product") or "").lower()
    if sport=="virtual" or product in {"efootball_gt","efootball_adriatic","vfootball","zoom"}:
        return MAX_LIVE_AGE_HOURS["virtual"]
    if sport=="tennis":
        return MAX_LIVE_AGE_HOURS["tennis"]
    return MAX_LIVE_AGE_HOURS["football"]

def stale_live_flag(row, now=None):
    """A stale LIVE flag cannot keep a match on Upcoming indefinitely."""
    now=now or NOW
    start=dt((row or {}).get("start_time") or (row or {}).get("timestamp") or (row or {}).get("date"))
    if start is None or start>now or not explicit_live(row):
        return False
    return (now-start)>timedelta(hours=live_age_limit_hours(row))

def high_vfootball_under_requires_research(product, line, side, exact_oos):
    """High VFootball Unders need a minimum exact-line chronological OOS sample."""
    if str(product or "").lower()!="vfootball" or str(side or "").lower()!="under":
        return False
    value=num(line)
    if value is None or value<VFOOTBALL_HIGH_UNDER_MIN_OOS_LINE:
        return False
    stats=exact_oos if isinstance(exact_oos,dict) else {}
    n=num(stats.get("n")) or 0
    hit=num(stats.get("hit_rate"))
    return n<VFOOTBALL_HIGH_UNDER_MIN_OOS_N or hit is None or hit<VFOOTBALL_HIGH_UNDER_MIN_OOS_HIT_RATE

def apply_bookmaker_fields(x):
    """Normalize current SportyBet quotes onto a unified prediction row."""
    winner=x.get("sportybet_winner_odds")
    totals=x.get("sportybet_total_games_odds") or []
    pick=str(x.get("pick") or "").lower()
    line=num(x.get("line"))
    quote=None
    if isinstance(winner,dict):
        side={"p1":"p1","p2":"p2","draw":"draw"}.get(pick)
        if side and num(winner.get(side)) is not None:
            quote=num(winner.get(side))
            x["sportybet_odds_market"]="winner"
            x["sportybet_odds_side"]=side
    if quote is None and isinstance(totals,list):
        for item in totals:
            if not isinstance(item,dict): continue
            il=num(item.get("line"))
            side=str(item.get("side") or "").lower()
            if line is not None and il is not None and abs(il-line)<0.001 and side==pick and num(item.get("odds")) is not None:
                quote=num(item.get("odds"))
                x["sportybet_odds_market"]="total"
                x["sportybet_odds_line"]=il
                x["sportybet_odds_side"]=side
                break
    if quote is not None:
        x["bookmaker_odds"]=quote
        x["sportybet_odds"]=quote
        x["bookmaker_available"]=True
        x["bookmaker_source"]="SportyBet NG"
        x["market_odds_timestamp"]=x.get("odds_timestamp")
    return x

def norm_name(v):
    return re.sub(r"[^a-z0-9]+"," ",str(v or "").lower()).strip()

def row_date(row):
    value=row.get("start_time") or row.get("timestamp") or row.get("date")
    d=dt(value)
    return d.date().isoformat() if d else ""

def match_key(row):
    sport=str(row.get("sport") or row.get("product") or "").lower()
    if sport=="virtual":
        sport=str(row.get("product") or sport).lower()
    p1=norm_name(row.get("player_1") or row.get("participant_1") or row.get("home") or row.get("team_1"))
    p2=norm_name(row.get("player_2") or row.get("participant_2") or row.get("away") or row.get("team_2"))
    day=row_date(row)
    if not p1 or not p2 or not day:
        return None
    pair="|".join(sorted((p1,p2)))
    return f"{sport}|{day}|{pair}"


def virtual_fixture_key(row):
    """Disambiguate recurring SportyBet session IDs using kickoff and stable handles."""
    import re
    product=str(row.get("product") or "").strip().lower()
    if not product:
        return None
    start=dt(row.get("start_time") or row.get("timestamp") or row.get("date"))
    if start is None:
        return None
    def identity(*keys):
        value=""
        for key in keys:
            if row.get(key):
                value=str(row.get(key)).strip()
                break
        embedded=re.search(r"\(([^()]*)\)\s*$",value)
        if embedded and embedded.group(1).strip():
            value=embedded.group(1).strip()
        return norm_name(value)
    p1=identity("participant_1","player_1","team_1","home")
    p2=identity("participant_2","player_2","team_2","away")
    if not p1 or not p2:
        return None
    minute=int(start.timestamp()//60)
    return f"{product}|{minute}|{'|'.join(sorted((p1,p2)))}"

def explicit_live(row):
    text=" ".join(str(row.get(k) or "") for k in ("match_status","matchStatus","status","state")).lower()
    return bool(row.get("live") or row.get("isLive") or re.search(r"(live|started|inprogress|playing|period|set)",text))

def explicit_terminal(row):
    if row.get("settled") is True or row.get("completed") is True or row.get("finished") is True or row.get("ended") is True:
        return True
    text=" ".join(str(row.get(k) or "") for k in ("match_status","matchStatus","status","state")).lower()
    return bool(re.search(r"(finished|ended|completed|settled|closed|full.?time)$",text))

def settlement_index():
    event_ids=set()
    keys=set()
    details={}

    def ingest(items, require_settled=True):
        for item in items if isinstance(items,list) else []:
            if not isinstance(item,dict):
                continue
            if require_settled and item.get("settled") is not True and item.get("win") is None:
                continue
            eid=str(item.get("event_id") or "").strip()
            if eid:
                event_ids.add(eid)
            key=match_key(item)
            if key:
                keys.add(key)
            # Virtual/eFootball event IDs can recur across neighbouring matches.
            # Only the product + kickoff minute + stable participant identities
            # form an authoritative settled-fixture key.
            product=str(item.get("product") or "").lower()
            if product in {"efootball_gt","efootball_adriatic","vfootball","zoom"} and item.get("win") is not None:
                fixture_key=virtual_fixture_key(item)
                settled_at=dt(item.get("settled_at"))
                if fixture_key and settled_at:
                    previous=details.get(fixture_key)
                    if previous is None or settled_at > (dt(previous.get("settled_at")) or datetime.min.replace(tzinfo=timezone.utc)):
                        details[fixture_key]=dict(item)

    ingest(load("prediction_history.json",[]),True)
    ingest(load("expansion_prediction_history.json",[]),True)
    ingest(load("virtual_lab_history.json",[]),True)
    # Darts/Table Tennis history rows are result-only ledgers, so every row is terminal.
    ingest(load("darts_history.json",[]),False)
    ingest(load("table_tennis_history.json",[]),False)
    return event_ids,keys,details

SETTLED_EVENT_IDS, SETTLED_MATCH_KEYS, SETTLED_DETAILS = settlement_index()

def settled_record(row):
    return SETTLED_DETAILS.get(virtual_fixture_key(row))

def add(rows, row, now=None, horizon=None):
    if not isinstance(row,dict):return
    now=now or NOW
    horizon=horizon or (now+timedelta(days=7))
    start=dt(row.get("start_time"))
    if not start or start>horizon:return
    eid=str(row.get("event_id") or "")
    if not eid:return

    # Terminal result state wins over every other display rule. For Virtual/
    # eFootball, retain an exact settled prediction match for the recent
    # settlement window so Upcoming can show the original selection with its
    # result instead of silently deleting it.
    # Historical Virtual/eFootball event IDs can recur across sessions. Never hide a
    # genuinely future fixture merely because its ID appeared in an older settlement
    # ledger. Event-id/match-key settlement is only authoritative once kickoff has
    # passed; explicit terminal provider state still wins immediately.
    started_or_due = bool(start and start <= now)
    is_virtual=(
        str(row.get("sport") or "").lower()=="virtual"
        or str(row.get("product") or "").lower() in {"efootball_gt","efootball_adriatic","vfootball","zoom"}
    )
    sr=settled_record(row) if is_virtual else None
    history_terminal=(
        virtual_fixture_key(row) in SETTLED_DETAILS
        if is_virtual
        else (eid in SETTLED_EVENT_IDS or match_key(row) in SETTLED_MATCH_KEYS)
    )
    terminal=explicit_terminal(row) or (started_or_due and history_terminal)
    if not terminal and stale_live_flag(row,now):
        DESK_FILTER_STATS["stale_live_flags_hidden"]+=1
        return
    if terminal:
        if sr and sr.get("settled_at"):
            try:
                settled_stamp=dt(sr.get("settled_at"))
                age=(now-settled_stamp).total_seconds() if settled_stamp else float("inf")
            except Exception:
                age=float("inf")
            if 0 <= age <= SETTLED_DESK_RETENTION_HOURS*3600:
                row["event_state"]="SETTLED"
                row["settled"]=True
                row["settled_at"]=sr.get("settled_at")
                row["final_score"]=sr.get("score") or sr.get("final_score")
                row["prediction_trace_id"]=sr.get("trace_id") or sr.get("record_id")
                # Show the actual O/U result for this forecast line, not the
                # independent collector's favourite side at that line.
                line=num(row.get("line"))
                score=row.get("final_score")
                total=None
                if isinstance(score,(list,tuple)) and len(score)>=2:
                    try: total=float(score[0])+float(score[1])
                    except (TypeError,ValueError): total=None
                elif isinstance(score,str) and ":" in score:
                    try: total=sum(float(x) for x in score.replace(" ","").split(":")[:2])
                    except (TypeError,ValueError): total=None
                if str(row.get("market") or "")=="over_under" and line is not None and total is not None:
                    row["settlement_result"]="PUSH" if total==line else ("over" if total>line else "under")
                else:
                    row["settlement_result"]=sr.get("result") or sr.get("actual_result")
            else:
                # Hide from Upcoming after the short grace period. The result
                # remains in Virtual Lab history and the desk learning ledger.
                DESK_FILTER_STATS["expired_settled_rows_hidden"]+=1
                return
        else:
            return

    # Upcoming is not a stale-fixture queue. Once kickoff has passed, keep a
    # row only when the provider explicitly reports it live, or when the exact
    # settled fixture matched above is inside the short result-display grace.
    # Missing/late settlement data must never make an old match look upcoming.
    settled_visible = str(row.get("event_state") or "").upper() == "SETTLED"
    if start <= now and not explicit_live(row) and not settled_visible:
        DESK_FILTER_STATS["past_kickoff_rows_hidden"]+=1
        return
    if explicit_live(row):
        row.setdefault("event_state","LIVE")
    else:
        row.setdefault("event_state","UPCOMING")
    row["settlement_tracked"]=bool(eid in SETTLED_EVENT_IDS or match_key(row) in SETTLED_MATCH_KEYS)
    rows.append(row)

def core_rows(rows, source_rows, selection_map=None):
    selection_map=selection_map or {}
    for r in source_rows if isinstance(source_rows,list) else []:
        sport=str(r.get("sport") or "").lower()
        if sport not in {"football","tennis","basketball"}:continue
        x=dict(r)
        x["source_engine"]="core_prediction_engine"
        tennis_watch=(
            sport=="tennis" and (
                str(r.get("prediction_status") or "")=="watch_projection"
                or str(r.get("qualification_status") or "")=="TENNIS_FORWARD_WATCH_NOT_QUALIFIED"
            )
        )
        # Keep the companion 14-day rows visible as research, without
        # upgrading their weaker ranking/form projection to a deep model.
        if tennis_watch:
            x["projection_tier"]="baseline_plus_enrichment"
            x["evidence_depth"]="tennis_forward_window_ranking_form_watch"
            x["betting_qualified"]=False
            x["qualified_for_builder"]=False
        else:
            x["projection_tier"]="deep_model"
            x["evidence_depth"]="published_model_plus_enrichment"
        x["paper_only"]=True
        x=apply_bookmaker_fields(x)
        key=(str(x.get("event_id") or ""),str(x.get("pick") or ""))
        selected=selection_map.get(key) or selection_map.get((str(x.get("event_id") or ""), ""))
        if isinstance(selected,dict):
            candidate_status=str(selected.get("candidate_status") or "")
            x["candidate_status"]=candidate_status or x.get("candidate_status")
            x["model_rating"]=selected.get("model_rating", x.get("model_rating"))
            x["candidate_group"]=selected.get("candidate_group", x.get("candidate_group"))
            # Candidate collection is model-first research data. Only an
            # explicit betting-qualified status may promote the core row.
            if candidate_status.startswith("BETTING_QUALIFIED"):
                x["qualification_status"]=candidate_status
                x["live_eligible"]=False
                x["qualification_basis"]=selected.get("qualification_basis")
            else:
                x["live_eligible"]=False
        add(rows,x)

def pdl_rows(rows, source_rows):
    for r in source_rows if isinstance(source_rows,list) else []:
        x=dict(r); x["source_engine"]="PDL-1.2"
        x["projection_tier"]="research_model"
        x["evidence_depth"]="dedicated_forward_model"
        x["paper_only"]=True
        add(rows,x)

def isolated_rows(rows, source_rows, sport, engine):
    for r in source_rows if isinstance(source_rows,list) else []:
        x=dict(r)
        x["sport"]=sport
        x["source_engine"]=engine
        if not x.get("start_time") and x.get("start_time_ms"):
            try:
                x["start_time"]=datetime.fromtimestamp(float(x["start_time_ms"])/1000,tz=timezone.utc).isoformat()
            except Exception:
                pass
        x["player_1"]=x.get("player_1") or x.get("home") or ""
        x["player_2"]=x.get("player_2") or x.get("away") or ""
        x["probability"]=num(x.get("confidence")) or num(x.get("model_prob_p1"))
        x["projection_tier"]="research_model" if x.get("qualified") else "testing_projection"
        x["evidence_depth"]="historical_walk_forward" if (x.get("promotion_gate") or x.get("qualified")) else "baseline_plus_current_feed"
        x["paper_only"]=True
        x=apply_bookmaker_fields(x)
        add(rows,x)

def load_virtual_history():
    history=load("virtual_lab_history.json",[])
    return [r for r in history if isinstance(r,dict) and r.get("market")=="ou" and r.get("win") is not None]

def build_efootball_directional_gate(eval_art, history):
    """Build independent product + exact-line + direction evidence for eFootball.

    Each product uses its own chronological walk-forward selection-line metrics
    and its own settled fixture history. Product-wide scores, another product's
    line results, repeated forecast rows and ambiguous settled scores never
    satisfy this gate. Both the holdout and recent window retain the existing
    >=30 rows / >=65% thresholds.
    """
    out = {}
    supported_products = {"efootball_gt", "efootball_adriatic"}
    by_key = defaultdict(dict)
    score_candidates = {}
    score_conflicts = set()
    direct_conflicts = set()

    def score_total(value):
        if value is None:
            return None
        parts = str(value).replace(" ", "").split(":")
        if len(parts) != 2:
            return None
        values = [num(part) for part in parts]
        if any(v is None or v < 0 or not float(v).is_integer() for v in values):
            return None
        return int(values[0]) + int(values[1])

    def selected_side(row):
        selection = str(row.get("selection") or "").strip().lower()
        if selection.startswith(("over", "o " , "o")):
            return "over"
        if selection.startswith(("under", "u ", "u")):
            return "under"
        return ""

    for row in history if isinstance(history, list) else []:
        if not isinstance(row, dict):
            continue
        product = str(row.get("product") or "").strip().lower()
        if product not in supported_products or row.get("market") != "ou" or row.get("win") is None:
            continue
        try:
            line = float(row.get("line"))
        except (TypeError, ValueError):
            continue
        if not math.isfinite(line):
            continue
        side = selected_side(row)
        if side not in {"over", "under"}:
            continue
        stamp = dt(row.get("settled_at") or row.get("timestamp"))
        fixture = virtual_fixture_key(row)
        # A recent result is useful only if it can be assigned to one uniquely
        # identified product fixture. Event IDs alone can recur across sessions.
        if stamp is None or not fixture:
            continue
        total = score_total(row.get("score") or row.get("final_score"))
        key = (product, line, side)
        record = {"win": bool(row.get("win")), "timestamp": stamp, "total": total}
        current = by_key[key].get(fixture)
        if current is None or stamp > current["timestamp"]:
            by_key[key][fixture] = record
            direct_conflicts.discard((key, fixture))
        elif stamp == current["timestamp"] and (
            record["win"] != current["win"] or (
                total is not None and current.get("total") is not None and total != current["total"]
            )
        ):
            direct_conflicts.add((key, fixture))

        if total is None:
            continue
        current_score = score_candidates.get(fixture)
        if current_score is None or stamp > current_score["timestamp"]:
            score_candidates[fixture] = {"total": total, "timestamp": stamp, "fixture_key": fixture}
            score_conflicts.discard(fixture)
        elif stamp == current_score["timestamp"] and total != current_score["total"]:
            score_conflicts.add(fixture)

    # If the latest settled score is contradictory, exclude that fixture rather
    # than taking whichever duplicate row happens to appear last in the ledger.
    unique_scores = {
        key: value for key, value in score_candidates.items()
        if key not in score_conflicts
    }

    participant_enabled = bool((eval_art.get("participant_feature_gate") or {}).get("pass")) if isinstance(eval_art, dict) else False
    for product in sorted(supported_products):
        product_selection_rows = (
            ((eval_art.get("by_product_selection_line") or {}).get(product) or {})
            if isinstance(eval_art, dict) else {}
        )
        candidate_keys = set(product_selection_rows) if isinstance(product_selection_rows, dict) else set()

        # Legacy GT-only diagnostics are a compatibility fallback for older
        # artifacts. Never use them to manufacture Adriatic line evidence.
        legacy_gt_rows = {}
        if product == "efootball_gt" and isinstance(eval_art, dict):
            legacy_gt_rows = ((eval_art.get("efootball_gt_diagnostics") or {}).get("selection") or {})
            if isinstance(legacy_gt_rows, dict):
                candidate_keys.update(legacy_gt_rows)

        for selection_key in sorted(candidate_keys):
            match = re.fullmatch(r"\s*([ou])\s*(\d+(?:\.\d+)?)\s*", str(selection_key).lower())
            if not match:
                continue
            side = "over" if match.group(1) == "o" else "under"
            line = float(match.group(2))

            # Canonical source: strict chronological metrics for this product,
            # this exact line and this exact side, using the same selected model
            # variant as the live forecast.
            evidence = exact_line_direction_oos(eval_art, product, line, side)
            holdout_n = int(evidence.get("n") or 0)
            holdout_hit = num(evidence.get("hit_rate"))

            # Compatibility with the older GT-only diagnostic shape. There is
            # deliberately no analogous cross-product fallback for Adriatic.
            if holdout_n <= 0 and product == "efootball_gt":
                legacy_line = legacy_gt_rows.get(str(selection_key)) if isinstance(legacy_gt_rows, dict) else None
                legacy_record = legacy_line.get(f"{line:g}") if isinstance(legacy_line, dict) else None
                variant = select_validated_virtual_model_variant(
                    eval_art, product, participant_enabled=participant_enabled
                )
                legacy_metrics = legacy_record.get(variant) if isinstance(legacy_record, dict) else None
                if isinstance(legacy_metrics, dict):
                    holdout_n = int(legacy_metrics.get("n") or 0)
                    holdout_hit = num(legacy_metrics.get("hit_rate"))

            is_half_line = abs((line % 1.0) - 0.5) < 1e-9
            if is_half_line:
                # Replay one actual score per fixture, but only from the same
                # product. This avoids counting several market-line rows from
                # one match as several recent outcomes.
                recent = [
                    {
                        "win": record["total"] > line if side == "over" else record["total"] < line,
                        "timestamp": record["timestamp"],
                    }
                    for record in unique_scores.values()
                    if record["fixture_key"].split("|", 1)[0] == product
                ]
                recent.sort(key=lambda row: row.get("timestamp") or datetime.min.replace(tzinfo=timezone.utc))
                recent = recent[-EFOOTBALL_DIRECTION_RECENT_WINDOW:]
                recent_source = "UNIQUE_SAME_PRODUCT_SETTLED_SCORE_REPLAY"
            else:
                exact_rows = []
                fixture_rows = by_key.get((product, line, side), {})
                for fixture, record in fixture_rows.items():
                    if ( (product, line, side), fixture) in direct_conflicts:
                        continue
                    # Integer goal lines can push. Require the verified score
                    # so pushes are excluded rather than silently counted as losses.
                    if record.get("total") is None or record["total"] == line:
                        continue
                    exact_rows.append({"win": record["win"], "timestamp": record["timestamp"]})
                exact_rows.sort(key=lambda row: row.get("timestamp") or datetime.min.replace(tzinfo=timezone.utc))
                recent = exact_rows[-EFOOTBALL_DIRECTION_RECENT_WINDOW:]
                recent_source = "UNIQUE_SAME_PRODUCT_EXACT_LINE_DIRECTION"

            recent_n = len(recent)
            recent_hit = (sum(1 for row in recent if row.get("win")) / recent_n) if recent_n else 0.0
            valid_holdout_hit = holdout_hit if holdout_hit is not None else 0.0
            passed = (
                holdout_n >= EFOOTBALL_DIRECTION_MIN_HOLDOUT_ROWS
                and valid_holdout_hit >= EFOOTBALL_DIRECTION_MIN_HIT_RATE
                and recent_n >= EFOOTBALL_DIRECTION_MIN_RECENT_ROWS
                and recent_hit >= EFOOTBALL_DIRECTION_MIN_HIT_RATE
            )
            out[(product, line, side)] = {
                "product": product,
                "line": line,
                "side": side,
                "pass": passed,
                "holdout_n": holdout_n,
                "holdout_hit_rate": round(valid_holdout_hit, 4) if holdout_hit is not None else None,
                "model_variant": evidence.get("variant"),
                "recent_n": recent_n,
                "recent_hit_rate": round(recent_hit, 4),
                "threshold": EFOOTBALL_DIRECTION_MIN_HIT_RATE,
                "recent_evidence_source": recent_source,
                "excluded_conflicting_score_fixtures": len(score_conflicts),
                "basis": "strict product-specific chronological holdout plus recent unique same-product fixture outcomes; integer-line pushes excluded",
            }
    return out


def efootball_recent_performance_gate(report, product="efootball_gt"):
    """Pause current eFootball qualification when recent product-wide results deteriorate."""
    report = report if isinstance(report, dict) else {}
    by_product = report.get("by_product") if isinstance(report.get("by_product"), dict) else {}
    product_report = by_product.get(product) if isinstance(by_product.get(product), dict) else {}
    if not product_report and product == "efootball_gt":
        product_report = report
    recent = product_report.get("recent_window") if isinstance(product_report, dict) else {}
    recent = recent if isinstance(recent, dict) else {}
    raw_n = num(recent.get("unique_fixtures"))
    n = int(raw_n) if raw_n is not None and raw_n >= 0 else 0
    decision_count = int(num(recent.get("decision_count")) or 0)
    accuracy = num(recent.get("accuracy"))
    brier = num(recent.get("brier"))
    evidence_ready = (
        recent.get("window_unit") == "unique_product_fixture_clusters"
        and n >= EFOOTBALL_RECENT_WINDOW_MIN_N
        and accuracy is not None
        and brier is not None
    )
    passed = bool(evidence_ready and accuracy >= EFOOTBALL_RECENT_MIN_HIT_RATE and brier <= EFOOTBALL_RECENT_MAX_BRIER)
    status = ("RECENT_PRODUCT_EVIDENCE_PENDING" if not evidence_ready else
              "PASS" if passed else "RECENT_PRODUCT_DRAWDOWN_PAUSE")
    return {
        "product": product, "pass": passed, "status": status, "recent_n": n,
        "recent_decisions": decision_count,
        "recent_accuracy": round(accuracy, 4) if accuracy is not None else None,
        "recent_brier": round(brier, 5) if brier is not None else None,
        "recent_window_unit": recent.get("window_unit"),
        "minimum_n": EFOOTBALL_RECENT_WINDOW_MIN_N,
        "minimum_accuracy": EFOOTBALL_RECENT_MIN_HIT_RATE,
        "maximum_brier": EFOOTBALL_RECENT_MAX_BRIER,
    }


def resolve_efootball_qualification_status(
    *,
    base_model_gate,
    model_line,
    edge,
    model_probability,
    active_comp,
    model_comp,
    product_bootstrap,
    directional_pass,
):
    """Apply the existing eFootball gates without letting product bootstrap bypass line evidence.

    A product-wide model validation can support discovery in a new competition,
    but cannot substitute for the exact line/side walk-forward plus recent
    settlement gate. Existing competition-and-line qualification remains intact.
    """
    if not base_model_gate:
        return "BASE_MODEL_GATE_PENDING"
    if not model_line:
        return "MODEL_LINE_SCOPE_GATE_PENDING"
    edge_value = num(edge)
    if edge_value is None:
        return "MARKET_EDGE_PENDING"
    if edge_value < 0.02:
        return "EDGE_BELOW_2PCT"
    probability = num(model_probability)
    if probability is None or probability < 0.65:
        return "MODEL_PROBABILITY_BELOW_0_65"
    if active_comp and model_comp:
        return "BETTING_QUALIFIED_PAPER"
    if product_bootstrap and directional_pass:
        return "BETTING_QUALIFIED_PAPER_BOOTSTRAP"
    if directional_pass:
        return "BETTING_QUALIFIED_PAPER_DIRECTIONAL"
    return "DIRECTIONAL_LINE_VALIDATION_GATE_PENDING"

def build_virtual_events(history, lifecycle, eligibility, participant_history_fresh=True, participant_freshness=None, evaluation=None):
    """Forward Virtual/eFootball projections using the same base qualification policy
    as the Virtual Lab, without waiting for participant enhancement to pass.
    """
    live=load("virtual_lab_live.json",{})
    events=live.get("events") if isinstance(live,dict) else []

    # The Virtual/eFootball desk is active around the clock. Do not make the
    # upcoming board wait for the separate 5-minute sync artifact when that
    # artifact is stale or has temporarily lost eFootball rows. Refresh the same
    # public SportyBet virtual connector in-process as a bounded fallback.
    live_refresh_meta={"attempted":False,"refreshed":False,"reason":"fresh_artifact"}
    try:
        live_updated=dt(live.get("updated_at")) if isinstance(live,dict) else None
        product_counts=live.get("product_counts") if isinstance(live,dict) else {}
        needs_refresh=(live_updated is None or live_updated < NOW-timedelta(minutes=7)
                       or int((product_counts or {}).get("efootball_gt") or 0)==0)
        if needs_refresh:
            from virtual_lab_sync import collect_proxy, collect_direct, compact
            live_refresh_meta={"attempted":True,"refreshed":False,"reason":"stale_or_missing_efootball"}
            try:
                raw,source=collect_proxy()
            except Exception:
                raw,source=collect_direct()
            refreshed=[]
            for item in raw:
                row=compact(item)
                if row and row.get("event_id") and row.get("product") in {"efootball_gt","efootball_adriatic","vfootball","zoom","other"}:
                    refreshed.append(row)
            if refreshed:
                refreshed.sort(key=lambda x:(x.get("start_time") or "",x.get("product") or "",x.get("event_id") or ""))
                events=refreshed
                counts={}
                for row in refreshed:
                    p=str(row.get("product") or "")
                    counts[p]=counts.get(p,0)+1
                live={"status":"LIVE","source":[source],"events_count":len(refreshed),"product_counts":counts,"events":refreshed,"updated_at":NOW.isoformat()}
                live_refresh_meta={"attempted":True,"refreshed":True,"reason":"stale_or_missing_efootball","events":len(refreshed),"product_counts":counts}
    except Exception as exc:
        live_refresh_meta={"attempted":True,"refreshed":False,"reason":"refresh_failed","error":str(exc)}
    eligibility=eligibility if isinstance(eligibility,dict) else {}
    lifecycle_profiles={}
    if isinstance(lifecycle,dict):
        for p in lifecycle.get("profiles") or []:
            if isinstance(p,dict) and p.get("participant_key"):
                lifecycle_profiles[str(p.get("participant_key"))]=p

    product_model_comp={
        str(k):{str(x).casefold() for x in (v or [])}
        for k,v in (eligibility.get("model_qualified_competitions_by_product") or {}).items()
    }
    product_model_line={
        str(k):{float(x) for x in (v or [])}
        for k,v in (eligibility.get("model_qualified_ou_lines_by_product") or {}).items()
    }
    product_active_comp={
        str(k):{str(x).casefold() for x in (v or [])}
        for k,v in (eligibility.get("eligible_competitions_by_product") or {}).items()
    }
    product_active_line={
        str(k):{float(x) for x in (v or [])}
        for k,v in (eligibility.get("eligible_ou_lines_by_product") or {}).items()
    }

    eval_art=evaluation if isinstance(evaluation,dict) else load("virtual_lab_model_eval.json",{})
    h=eval_art.get("holdout_metrics") or {}
    market=h.get("market") or {}
    variants=["efootball_shape","poisson_prior","poisson"]
    viable=[h.get(name) for name in variants if isinstance(h.get(name),dict) and int(h.get(name,{}).get("n") or 0)>=30]
    best=min(viable,key=lambda m:(float(m.get("brier",9)),float(m.get("log_loss",9))) if m else (9,9)) if viable else None
    base_model_gate=bool(best and market and
        float(best.get("brier",9))<float(market.get("brier",0)) and
        float(best.get("log_loss",9))<float(market.get("log_loss",0)) and
        float(best.get("ece",9))<=float(market.get("ece",9))+.02)
    participant_gate=bool((eval_art.get("participant_feature_gate") or {}).get("pass"))

    # Validated product-bootstrap lane for new eFootball competition names.
    # This preserves the existing model/line/odds/edge gates while removing the
    # brittle requirement that every newly appearing competition already have
    # its own promoted-history record.
    product_bootstrap_gate={}
    for product,metrics in (eval_art.get("by_product") or {}).items():
        if not str(product).startswith("efootball_") or not isinstance(metrics,dict):
            continue
        market_m=metrics.get("market") or {}
        viable_m=[]
        viable_details=[]
        for variant_name in ("poisson","poisson_prior","efootball_shape"):
            m=metrics.get(variant_name)
            if not isinstance(m,dict): continue
            if int(m.get("n") or 0)<300: continue
            if float(m.get("brier",9))>=float(market_m.get("brier",0)): continue
            if float(m.get("log_loss",9))>=float(market_m.get("log_loss",0)): continue
            if float(m.get("ece",9))>float(market_m.get("ece",9))+.02: continue
            viable_m.append(variant_name)
            viable_details.append({
                "variant":variant_name,
                "hit_rate":round(float(m.get("hit_rate",0)),4),
                "brier":round(float(m.get("brier",9)),4),
                "log_loss":round(float(m.get("log_loss",9)),4),
                "ece":round(float(m.get("ece",9)),4)
            })
        product_bootstrap_gate[str(product)]=bool(
            viable_m and max(float(metrics.get(v,{}).get("hit_rate",0)) for v in viable_m)>=EFOOTBALL_PRODUCT_MIN_HIT_RATE
        )

    directional_gate=build_efootball_directional_gate(eval_art, history)
    desk_learning=load(EFOOTBALL_DESK_LEARNING_PATH,{})
    desk_learning_by_product=(desk_learning.get("by_product") or {}) if isinstance(desk_learning,dict) else {}

    # Build the chronological Virtual Lab event history once per board refresh.
    # Reusing it for every current eFootball market keeps the five-minute desk
    # refresh bounded while preserving strict pre-event information flow.
    validated_history_events=[]
    validated_vl_probs=None
    validated_fit_lambda=None
    try:
        from virtual_lab_model_eval import build_events as _build_vl_events, fit_lambda as _fit_vl_lambda, probs as _vl_probs
        validated_history_events=_build_vl_events(history)
        validated_vl_probs=_vl_probs
        validated_fit_lambda=_fit_vl_lambda
    except Exception:
        validated_history_events=[]
        validated_vl_probs=None
        validated_fit_lambda=None

    # Fit one stable lambda per product from the latest settled history.
    # Never recompute the grid separately for every fixture/market.
    product_points={}
    product_lambdas={}
    for r in history or []:
        if not isinstance(r,dict) or r.get("market")!="ou" or r.get("win") is None:
            continue
        product=str(r.get("product") or "")
        try:
            line_value=float(r.get("line"))
            prob_value=float(r.get("model_prob"))
        except (TypeError,ValueError):
            continue
        if not product:
            continue
        selected_prob=prob_value if str(r.get("selection") or "").upper().startswith("O") else 1-prob_value
        product_points.setdefault(product,[]).append((line_value,selected_prob))
    for product,points in product_points.items():
        if not points:
            continue
        best_lam=(2.5,float("inf"))
        for i in range(25,1201,5):
            candidate=i/100
            err=0.0
            for ln,prob in points:
                k=max(0,math.floor(float(ln)))
                pmf=math.exp(-candidate)
                cdf=pmf
                for j in range(1,k+1):
                    pmf*=candidate/j
                    cdf+=pmf
                pred=clamp(1-cdf)
                err+=(pred-float(prob))**2
            err/=len(points)
            if err<best_lam[1]:
                best_lam=(candidate,err)
        product_lambdas[product]=best_lam[0]

    out=[]
    for e in events if isinstance(events,list) else []:
        start=dt(e.get("start_time"))
        if not start or start<NOW-timedelta(minutes=30) or start>HORIZON:
            continue
        product=str(e.get("product") or "")
        if product not in {"efootball_gt","efootball_adriatic","vfootball"}:
            # eAdriatic gets its own forward forecast and calibration stream.
            # Its empty historical record must be allowed to warm up; it never
            # borrows GT history or bypasses product/model qualification gates.
            continue
        competition=str(e.get("competition") or e.get("tournament") or "Virtual")
        home=str(e.get("participant_1") or e.get("team_1") or e.get("home") or "")
        away=str(e.get("participant_2") or e.get("team_2") or e.get("away") or "")
        p1_profile=lifecycle_profiles.get(f"{product}|{home.strip().casefold()}") if home else None
        p2_profile=lifecycle_profiles.get(f"{product}|{away.strip().casefold()}") if away else None
        participant_history=max(int((p1_profile or {}).get("settled_matches") or 0),int((p2_profile or {}).get("settled_matches") or 0))
        participant_hot=any((p or {}).get("monitor_grade")=="HOT_WATCH" for p in (p1_profile,p2_profile) if isinstance(p,dict))
        participant_status="PARTICIPANT_HOT_WATCH" if participant_hot else ("PARTICIPANT_TRACKED" if participant_history>=3 else "PARTICIPANT_NEW")
        # Pick a base model from untouched holdout metrics for this product.
        # The participant overlay can only run when its independent gate passes
        # and it also beats this product's selected base model.
        selected_model_variant=select_validated_virtual_model_variant(
            eval_art, product, participant_enabled=participant_gate
        )
        live_ladder_points=virtual_market_ladder_points(e)
        for market in e.get("markets") or []:
            name=str(market.get("name") or "").lower()
            mid=str(market.get("id") or "")
            if mid not in {"18","189"} and "total" not in name and "over/under" not in name:
                continue
            line=virtual_market_line(market)
            if line is None:
                continue

            # De-vig current O/U probabilities from the actual SportyBet market.
            outcomes=market.get("outcomes") or []
            over_odds=next((num(o.get("odds")) for o in outcomes if str(o.get("name") or "").lower().startswith("over") and num(o.get("odds")) and num(o.get("odds"))>1),None)
            under_odds=next((num(o.get("odds")) for o in outcomes if str(o.get("name") or "").lower().startswith("under") and num(o.get("odds")) and num(o.get("odds"))>1),None)
            market_over=market_under=None
            if over_odds and under_odds:
                inv_over,inv_under=1/over_odds,1/under_odds
                total_inv=inv_over+inv_under
                market_over=inv_over/total_inv
                market_under=inv_under/total_inv

            # Use the same time-safe walk-forward eFootball model family as
            # scripts/virtual_lab_model_eval.py. The current SportyBet quote is
            # used only to fit the event-level line-ladder Poisson anchor; all
            # historical shape/participant learning is strictly pre-event.
            over=under=None
            validated_over=validated_under=None
            validated_meta={}
            try:
                if validated_vl_probs is None or validated_fit_lambda is None:
                    raise RuntimeError("validated walk-forward model helpers unavailable")
                prior_events=[h_event for h_event in validated_history_events if ts(h_event.get("timestamp")) < start.timestamp()]
                # Fit against the rest of the current O/U ladder and leave the
                # target line out. Fitting lambda to this line's own odds makes
                # the model circular and invalidates its advertised value edge.
                current_lambda,lambda_fit_meta=fit_virtual_target_lambda(
                    live_ladder_points,
                    line,
                    validated_fit_lambda,
                    product_lambdas.get(product,2.5),
                )
                if current_lambda is None:
                    current_lambda=float(product_lambdas.get(product,2.5))
                    lambda_fit_meta={"source":"default_product_lambda_fallback","fit_points":0,"target_line_excluded":True}
                current_event=virtual_live_event_context(
                    e,start,product,competition,home,away,line,current_lambda
                )
                for side,mp in (("over",market_over),("under",market_under)):
                    if mp is None:
                        continue
                    row={"line":float(line),"model_prob":float(mp),"selection":side,"win":None}
                    result=validated_vl_probs(prior_events,current_event,row)
                    side_probability=virtual_model_side_probability(
                        result, selected_model_variant, side
                    )
                    if side_probability is None:
                        continue
                    if side=="over":
                        validated_over=side_probability
                    else:
                        validated_under=side_probability
                    validated_meta[side]={
                        "market_side_probability":float(mp),
                        "selected_model_variant":selected_model_variant,
                        "selected_side_model_probability":side_probability,
                        "poisson_over_probability":result[1],
                        "product_prior_over_probability":result[2],
                        "efootball_shape_over_probability":result[6],
                        "participant_model_over_probability":result[4],
                        "participant_history_n":result[5],
                        "efootball_shape_n":result[7],
                        "efootball_shape_weight":result[8],
                        "lambda_fit":lambda_fit_meta,
                    }
            except Exception as exc:
                validated_meta={"error":str(exc)[:240]}
            if validated_over is None or validated_under is None:
                lam=float(product_lambdas.get(product,2.5))
                k=max(0,math.floor(line))
                pmf=math.exp(-lam); cdf=pmf
                for i in range(1,k+1):
                    pmf*=lam/i; cdf+=pmf
                fallback_over=clamp(1-cdf)
                validated_over=validated_over if validated_over is not None else fallback_over
                validated_under=validated_under if validated_under is not None else clamp(1-fallback_over)
                validated_meta["fallback"]="product_lambda"
            raw_over=clamp(validated_over)
            raw_under=clamp(validated_under)
            # Desk learning is product-specific. Prefer a mature exact
            # product+line+direction calibration; fall back to a mature
            # probability bucket only when no exact profile is available.
            product_desk_learning=desk_learning_by_product.get(product,{}) if isinstance(desk_learning_by_product,dict) else {}
            if not product_desk_learning and product=="efootball_gt" and isinstance(desk_learning,dict):
                # Backward compatibility with reports written before by_product.
                product_desk_learning={
                    "calibration": desk_learning.get("calibration") or {},
                    "raw_probability_calibration": desk_learning.get("raw_probability_calibration") or {},
                    "exact_selection": desk_learning.get("exact_selection") or {},
                    "settled_predictions": desk_learning.get("settled_predictions") or 0,
                }
            product_desk_calibration=product_desk_learning.get("calibration") or {}
            product_exact_profiles=product_desk_learning.get("exact_selection") or {}
            product_recent_performance_gate=(
                efootball_recent_performance_gate(desk_learning,product)
                if product.startswith("efootball") else {"product":product,"pass":True,"status":"NOT_APPLICABLE"}
            )

            over, over_learning_source, over_learning_profile=calibrate_desk_probability(
                raw_over, line, "over", product_desk_learning
            )
            under, under_learning_source, under_learning_profile=calibrate_desk_probability(
                raw_under, line, "under", product_desk_learning
            )
            chosen_pick="over" if over>=under else "under"
            chosen_model=over if chosen_pick=="over" else under
            raw_chosen_model=raw_over if chosen_pick=="over" else raw_under
            chosen_market=market_over if chosen_pick=="over" else market_under
            chosen_learning_source=over_learning_source if chosen_pick=="over" else under_learning_source
            chosen_learning_profile=over_learning_profile if chosen_pick=="over" else under_learning_profile
            # Expose the exact line/direction sample even during calibration
            # warm-up so the desk can show users whether this line is learned.
            chosen_exact_profile=product_exact_profiles.get(f"{float(line):g}|{chosen_pick}",{})
            chosen_exact_n=int(chosen_exact_profile.get("n") or 0)
            chosen_exact_accuracy=num(chosen_exact_profile.get("accuracy"))
            bucket_key=str(min(0.95,max(0.50,(math.floor(raw_chosen_model/0.05)*0.05)))).rstrip("0").rstrip(".")
            edge=chosen_model-chosen_market if chosen_market is not None else None

            comp_key=competition.casefold()
            active_comp=comp_key in product_active_comp.get(product,set())
            active_line=float(line) in product_active_line.get(product,set())
            model_comp=comp_key in product_model_comp.get(product,set())
            model_line=float(line) in product_model_line.get(product,set())

            directional_key=(product,float(line),chosen_pick)
            directional=directional_gate.get(directional_key,{})
            exact_oos=exact_line_direction_oos(eval_art,product,line,chosen_pick)
            high_vfootball_under_pending=high_vfootball_under_requires_research(
                product,line,chosen_pick,exact_oos
            )
            if product.startswith("efootball"):
                qualification_status=resolve_efootball_qualification_status(
                    base_model_gate=base_model_gate,
                    model_line=model_line,
                    edge=edge,
                    model_probability=chosen_model,
                    active_comp=active_comp,
                    model_comp=model_comp,
                    product_bootstrap=product_bootstrap_gate.get(product,False),
                    directional_pass=bool(directional.get("pass")),
                )
                if qualification_status in QUALIFIED_VIRTUAL_STATUSES and not product_recent_performance_gate["pass"]:
                    qualification_status=product_recent_performance_gate["status"]
                    DESK_FILTER_STATS["virtual_rows_held_for_recent_product_drawdown"]+=1
            elif product=="vfootball":
                # A very high Under estimate is not enough on its own. Guard
                # U7.5/U8.5 and higher until the exact direction has >=30
                # chronological out-of-sample rows at the configured hit rate.
                if high_vfootball_under_pending:
                    qualification_status="HIGH_LINE_UNDER_EVIDENCE_GATE_PENDING"
                elif not base_model_gate:
                    qualification_status="BASE_MODEL_GATE_PENDING"
                elif not active_line or not model_line:
                    qualification_status="MODEL_LINE_SCOPE_GATE_PENDING"
                elif edge is None:
                    qualification_status="MARKET_EDGE_PENDING"
                elif edge<0.02:
                    qualification_status="EDGE_BELOW_2PCT"
                elif chosen_model<0.65:
                    qualification_status="MODEL_PROBABILITY_BELOW_0_65"
                elif active_comp and model_comp:
                    qualification_status="BETTING_QUALIFIED_PAPER"
                else:
                    qualification_status="MODEL_SCOPE_GATE_PENDING"
            else:
                qualification_status="RESEARCH_PROJECTION"

            pre_window_qualification_status=qualification_status
            qualification_status=apply_virtual_kickoff_window_gate(qualification_status,start,NOW)
            qualification_status=apply_virtual_participant_history_freshness_gate(
                qualification_status, participant_history_fresh
            )
            if pre_window_qualification_status in QUALIFIED_VIRTUAL_STATUSES and qualification_status=="KICKOFF_WINDOW_PENDING":
                DESK_FILTER_STATS["virtual_market_rows_held_for_kickoff_window"]+=1
            if not participant_history_fresh:
                DESK_FILTER_STATS["virtual_rows_held_for_stale_participant_history"]+=1
            qualified=qualification_status in QUALIFIED_VIRTUAL_STATUSES
            kickoff_minutes_remaining=virtual_kickoff_window_minutes(start,NOW)
            kickoff_window_pass=bool(kickoff_minutes_remaining is not None and 0 < kickoff_minutes_remaining <= QUALIFIED_VIRTUAL_KICKOFF_WINDOW_MINUTES)
            poisson_shadow_probability, poisson_shadow_source, poisson_shadow_reason = prospective_poisson_shadow_decision(
                validated_meta, product, chosen_pick
            )
            add(out,{
                "sport":"virtual",
                "product":product,
                "league":competition,
                "event_id":str(e.get("event_id") or ""),
                "start_time":start.isoformat(),
                "kickoff_minutes_remaining":kickoff_minutes_remaining,
                "qualified_kickoff_window_minutes":QUALIFIED_VIRTUAL_KICKOFF_WINDOW_MINUTES,
                "kickoff_window_gate_pass":kickoff_window_pass,
                "pre_kickoff_window_qualification_status":pre_window_qualification_status,
                "player_1":home,
                "player_2":away,
                "market":"over_under",
                "line":line,
                "pick":chosen_pick,
                "probability":round(chosen_model,4),
                "probabilities":{"over":round(over,4),"under":round(under,4)},
                "raw_model_probability":round(raw_chosen_model,4),
                "poisson_shadow_probability":round(poisson_shadow_probability,4) if poisson_shadow_probability is not None else None,
                "poisson_shadow_source":poisson_shadow_source,
                "poisson_shadow_reason":poisson_shadow_reason,
                "validated_model_family":f"walk_forward_efootball_{selected_model_variant}",
                "validated_model_variant":selected_model_variant,
                "validated_model_over_probability":round(raw_over,4),
                "validated_model_under_probability":round(raw_under,4),
                "validated_model_components":validated_meta,
                "desk_learning_active":over_learning_source!="NONE" or under_learning_source!="NONE",
                "desk_learning_settled_n":int(product_desk_learning.get("settled_predictions") or 0),
                "recent_product_performance_gate":product_recent_performance_gate,
                "desk_learning_bucket":bucket_key,
                "desk_learning_adjustment_source":(
                    chosen_learning_source if chosen_learning_source!="NONE"
                    else ("SIDE_COMPARISON_ONLY" if over_learning_source!="NONE" or under_learning_source!="NONE" else "NONE")
                ),
                "desk_learning_exact_n":chosen_exact_n,
                "desk_learning_exact_accuracy":round(chosen_exact_accuracy,4) if chosen_exact_accuracy is not None else None,
                "walkforward_exact_line_n":int(exact_oos.get("n") or 0),
                "walkforward_exact_line_hit_rate":exact_oos.get("hit_rate"),
                "walkforward_exact_line_brier":exact_oos.get("brier"),
                "walkforward_exact_line_model_variant":exact_oos.get("variant"),
                "walkforward_exact_line_status":(
                    "INSUFFICIENT_SAMPLE" if int(exact_oos.get("n") or 0)<VFOOTBALL_HIGH_UNDER_MIN_OOS_N
                    else "WALK_FORWARD_SAMPLE_AVAILABLE_NOT_QUALIFICATION"
                ),
                "desk_calibrated_probability":round(chosen_model,4),
                "market_reference_probability":round(chosen_market,4) if chosen_market is not None else None,
                "model_edge_vs_market":round(edge,4) if edge is not None else None,
                "model_fair_odds":round(1/chosen_model,3) if chosen_model else None,
                "bookmaker_odds":(over_odds if chosen_pick=="over" else under_odds) if (over_odds or under_odds) else None,
                "sportybet_odds":(over_odds if chosen_pick=="over" else under_odds) if (over_odds or under_odds) else None,
                "sportybet_odds_market":"total",
                "sportybet_odds_line":line,
                "sportybet_odds_side":chosen_pick,
                "sportybet_over_odds":over_odds,
                "sportybet_under_odds":under_odds,
                "bookmaker_available":bool(over_odds and under_odds),
                "bookmaker_source":"SportyBet NG" if (over_odds or under_odds) else None,
                "market_odds_timestamp":e.get("timestamp") or e.get("captured_at") or live.get("updated_at"),
                "prediction_status":"betting_qualified_paper" if qualified else "research_projection",
                "projection_tier":"deep_research_projection",
                "evidence_depth":(
                    f"desk_calibrated_walk_forward_{selected_model_variant}"
                    if (over_learning_source!="NONE" or under_learning_source!="NONE")
                    else (f"walk_forward_{selected_model_variant}_plus_exact_direction" if directional.get("pass") else
                          (f"walk_forward_{selected_model_variant}" if validated_meta else
                           ("participant_lifecycle_plus_base_model" if participant_history>=3 else "feed_discovered_base_model")))
                ),
                "participant_status":participant_status,
                "participant_history_fresh":bool(participant_history_fresh),
                "participant_history_age_minutes":(participant_freshness or {}).get("max_age_minutes"),
                "participant_history_stale_reason":None if participant_history_fresh else (
                    (participant_freshness or {}).get("reason") or "participant history/model evidence has not been refreshed"
                ),
                "participant_history_rows":participant_history,
                "participant_hot_watch":participant_hot,
                "participant_enhancement_gate":participant_gate,
                "product_bootstrap_gate":product_bootstrap_gate.get(product,False),
                "directional_line_gate_pass":bool(directional.get("pass")),
                "directional_line_holdout_n":directional.get("holdout_n"),
                "directional_line_holdout_hit_rate":directional.get("holdout_hit_rate"),
                "directional_line_recent_n":directional.get("recent_n"),
                "directional_line_recent_hit_rate":directional.get("recent_hit_rate"),
                "directional_line_gate_basis":directional.get("basis"),
                "product_model_min_holdout_hit_rate":EFOOTBALL_PRODUCT_MIN_HIT_RATE if product.startswith("efootball") else None,
                "base_model_gate":base_model_gate,
                "raw_competition_eligible":active_comp,
                "raw_line_eligible":active_line,
                "model_competition_qualified":model_comp,
                "model_line_qualified":model_line,
                "qualification_status":qualification_status,
                "betting_qualified":qualified,
                "qualified_for_builder":qualified,
                "qualification_engine":"Virtual Lab base walk-forward gate + model-qualified line + current SportyBet edge + model evidence + fresh exact quote + kickoff within 60 minutes",
                "model":f"Virtual Lab walk-forward eFootball {selected_model_variant.replace('_',' ')} model",
                "model_version":f"VL-EFOOTBALL-{selected_model_variant.upper()}-WF-4.0",
                "paper_only":True,
                "identity_verified":bool(home and away),
            })
    shadow_coverage = prospective_poisson_shadow_coverage(out)
    return out, {
        "status":"base_model_policy_parity",
        "historical_events":len(history or []),
        "base_model_gate":base_model_gate,
        "participant_enhancement_gate":participant_gate,
        "efootball_gt_recent_performance_gate":efootball_recent_performance_gate(desk_learning,"efootball_gt"),
        "efootball_adriatic_recent_performance_gate":efootball_recent_performance_gate(desk_learning,"efootball_adriatic"),
        "participant_history_freshness":participant_freshness or {"fresh":bool(participant_history_fresh)},
        "live_refresh":live_refresh_meta,
        "prospective_poisson_shadow_coverage":shadow_coverage,
    }

def build_under_line_evidence(rows, minimum_line=6.5):
    """Summarize virtual Under lines from 6.5 upward for research diagnostics only."""
    grouped={}
    for row in rows if isinstance(rows,list) else []:
        if str(row.get("sport") or "").lower()!="virtual" or str(row.get("pick") or "").lower()!="under":
            continue
        line=num(row.get("line"))
        if line is None or line<minimum_line:
            continue
        product=str(row.get("product") or "unknown")
        key=f"{product}|{line:g}|under"
        record={
            "product":product,"line":line,"side":"under","event_rows":1,
            "walkforward_n":int(row.get("walkforward_exact_line_n") or 0),
            "walkforward_hit_rate":row.get("walkforward_exact_line_hit_rate"),
            "walkforward_brier":row.get("walkforward_exact_line_brier"),
            "walkforward_model_variant":row.get("walkforward_exact_line_model_variant"),
            "qualification_status":row.get("qualification_status") or "NOT_QUALIFIED",
            "betting_qualified":bool(row.get("betting_qualified")),
        }
        previous=grouped.get(key)
        if previous:
            previous["event_rows"]+=1
            previous["betting_qualified"]=previous["betting_qualified"] or record["betting_qualified"]
        else:
            grouped[key]=record
    return grouped

def core_feed_stale(generated_at, now):
    """Treat a missing or older-than-four-hours core prediction feed as stale."""
    stamp = dt(generated_at)
    return stamp is None or stamp < now - timedelta(hours=4)


def missing_core_tennis_tours(rows, now=NOW):
    """Find ATP/WTA tours missing from the next-seven-day core feed."""
    required = {"ATP", "WTA"}
    horizon = now + timedelta(days=7)
    present = set()
    for row in rows if isinstance(rows, list) else []:
        if str(row.get("sport") or "").lower() != "tennis":
            continue
        start = dt(row.get("start_time"))
        if start is None or start <= now or start > horizon:
            continue
        tour = str(row.get("league") or row.get("tour") or "").strip().upper()
        if tour in required:
            present.add(tour)
    return sorted(required - present)


def merge_live_core_refresh(rows, refreshed_rows):
    """Replace stale core copies with fresh model rows for the same fixture."""
    refreshed_ids = {
        str(row.get("event_id") or "")
        for row in refreshed_rows if isinstance(row, dict) and row.get("event_id")
    }
    retained = [
        row for row in rows
        if not (
            isinstance(row, dict)
            and str(row.get("source_engine") or "") == "core_prediction_engine"
            and str(row.get("event_id") or "") in refreshed_ids
        )
    ]
    return retained + [row for row in refreshed_rows if isinstance(row, dict)]


def main():
    rows=[]
    for key in DESK_FILTER_STATS:
        DESK_FILTER_STATS[key]=0
    lifecycle=load("virtual_lab_participant_lifecycle.json",{})
    virtual_status=load("virtual_lab_status.json",{})
    virtual_evaluation=load("virtual_lab_model_eval.json",{})
    participant_history_fresh, participant_freshness = virtual_participant_data_freshness(
        lifecycle, virtual_status, virtual_evaluation, NOW
    )
    core_source=load("predictions.json",[])
    missing_tennis_tours = missing_core_tennis_tours(core_source, NOW)
    selected_rows=load("selection_candidates.json",[])
    selection_map={}
    for s in selected_rows if isinstance(selected_rows,list) else []:
        selection_map[(str(s.get("event_id") or ""),str(s.get("pick") or ""))]=s
        selection_map.setdefault((str(s.get("event_id") or "")),s)
    core_rows(rows,core_source,selection_map)

    # Independent live refresh fallback: if the committed core feed is stale or
    # unexpectedly empty, rebuild current Football/Tennis projections directly
    # from the public schedule/model engine for the unified board. This does not
    # replace the canonical production artifact; it keeps the forward desk alive.
    try:
        core_generated_at=load("pipeline_status.json",{}).get("updated_at")
        core_stale=core_feed_stale(core_generated_at,NOW)
    except Exception:
        core_stale=True
    # A full but expired core feed is still unusable. Previously the row-count
    # check suppressed the live Football/Tennis refresh whenever old fixtures
    # remained in predictions.json, leaving Upcoming populated by virtual rows.
    if core_stale or len(core_source)<10 or missing_tennis_tours:
        try:
            from predict_today import fetch_current_predictions
            live_predictions, live_errors, _qc = fetch_current_predictions(include_watch=True)
            refreshed_rows=[]
            for r in live_predictions:
                x=dict(r)
                x["source_engine"]="unified_live_refresh"
                if str(x.get("sport") or "").lower()=="tennis":
                    # This direct schedule/ranking-form fallback restores fixture
                    # visibility when the canonical pipeline is stale. It is not
                    # the validated ATP prequential engine and must never qualify
                    # a tennis row for the Builder.
                    is_wta=str(x.get("league") or "").upper()=="WTA"
                    x["prediction_status"]="watch_projection"
                    x["projection_tier"]="baseline_plus_enrichment"
                    x["evidence_depth"]="wta_ranking_form_research_baseline" if is_wta else "tennis_live_refresh_ranking_form_watch"
                    x["qualification_status"]="TENNIS_WTA_RESEARCH_ONLY_NOT_QUALIFIED" if is_wta else "TENNIS_LIVE_REFRESH_WATCH_NOT_QUALIFIED"
                    x["betting_qualified"]=False
                    x["qualified_for_builder"]=False
                    x["research_only"]=True
                    x["live_eligible"]=False
                else:
                    x["projection_tier"]="deep_model"
                    x["evidence_depth"]="fresh_public_schedule_plus_model"
                x["paper_only"]=True
                add(refreshed_rows,x)
            rows=merge_live_core_refresh(rows,refreshed_rows)
            live_meta={"attempted":True,"rows":len(live_predictions),"refreshed_rows":len(refreshed_rows),"replaced_stale_core_rows":len(refreshed_rows),"reason":"missing_tennis_tour_coverage" if missing_tennis_tours else ("stale_core_feed" if core_stale else "core_feed_empty"),"missing_tennis_tours":missing_tennis_tours,"errors":live_errors}
        except Exception as exc:
            live_meta={"attempted":True,"rows":0,"errors":[str(exc)]}
    else:
        live_meta={"attempted":False,"rows":0,"errors":[]}

    pdl_rows(rows,load("pdl_predictions.json",[]))
    # Darts-X and Table Tennis-X are retired from the active desk. Their
    # historical artifacts remain preserved, but no new rows enter Upcoming.
    core_rows(rows,load("basketball_predictions.json",[]),selection_map)
    virtual, virtual_meta=build_virtual_events(
        load_virtual_history(), lifecycle, load("virtual_lab_eligibility.json",{}),
        participant_history_fresh=participant_history_fresh,
        participant_freshness=participant_freshness,
        evaluation=virtual_evaluation,
    )
    rows.extend(virtual)

    # Fallback/augmentation: some expansion artifacts are generated separately
    # from the core feed. Merge them without duplicating event IDs.
    for name in ("ere_divisie_predictions.json",):
        for r in load(name,[]) if isinstance(load(name,[]),list) else []:
            x=dict(r);x.setdefault("source_engine",name.replace("_predictions.json",""))
            x.setdefault("projection_tier","research_model")
            x.setdefault("evidence_depth","experimental")
            x.setdefault("paper_only",True)
            add(rows,x)

    by_id={}
    for r in rows:
        eid=str(r.get("event_id") or "")
        if not eid:continue
        # Preserve distinct markets/lines for the same fixture (e.g. O/U 1.5,
        # 2.5 and 3.5) while still collapsing duplicate copies of one projection.
        market=str(r.get("market") or "winner")
        line=r.get("line")
        pick=str(r.get("pick") or "")
        key=f"{eid}|{market}|{line}|{pick}"
        rank={"deep_model":5,"deep_research_projection":4,"research_model":3,"baseline_plus_enrichment":2,"testing_projection":2,"baseline":1}
        prev=by_id.get(key)
        if prev is None or rank.get(str(r.get("projection_tier")),0)>rank.get(str(prev.get("projection_tier")),0):
            by_id[key]=r
    retired_sports={"darts","table_tennis","basketball"}
    retired_leagues={"EPL","MLS","Primeira Liga","Serie A","Saudi Pro League"}
    final=[r for r in by_id.values()
           if str(r.get("sport") or "").lower() not in retired_sports
           and str(r.get("league") or "") not in retired_leagues]
    final=sorted(final,key=lambda x:(str(x.get("start_time") or ""),str(x.get("sport") or "")))
    dates=defaultdict(int);sports=defaultdict(int)
    for r in final:
        dates[str(r.get("start_time") or "")[:10]]+=1
        sports[str(r.get("sport") or "unknown")]+=1
    pending_settlement=sum(1 for r in final if r.get("event_state")=="PENDING_SETTLEMENT")
    live_count=sum(1 for r in final if r.get("event_state")=="LIVE")
    result={
        "generated_at":NOW.isoformat(),
        "horizon_days":7,
        "mode":"PAPER_ONLY",
        "policy":{
            "visibility":"Every current future fixture with a readable source/model path is visible; terminal/settled fixtures are removed from this board.",
            "confidence":"Evidence depth changes confidence/status; it does not erase the fixture.",
            "settlement":"Completed events disappear from Upcoming through the settlement/result ledgers; their outcomes remain in permanent history and feed the next model/lifecycle cycle.",
            "ranking":"Deep model > deep research projection > research model > testing projection.",
            "market_rule":"Market prices are reference/enrichment data, never displayed as independent model probabilities.",
            "real_money":False,
        },
        "summary":{"events":len(final),"sports":dict(sorted(sports.items())),"dates":dict(sorted(dates.items())),"live":live_count,"pending_settlement":pending_settlement,"settled_hidden":len(SETTLED_EVENT_IDS),"virtual_model":virtual_meta,"live_core_refresh":live_meta,
                   "publication_filters":dict(DESK_FILTER_STATS)},
        "events":final,
    }
    # Cloudflare Pages rejects any single static asset >=25 MiB. The event payload can
    # exceed that limit when emitted with indentation; compact JSON preserves the
    # complete board and keeps the published artifact safely below the limit.
    OUTPUT.write_text(json.dumps(result,ensure_ascii=False,separators=(",",":"))+"\n",encoding="utf-8")
    # Surface Under 6.5 and higher totals for line-specific diagnostics only.
    high_line_under=build_under_line_evidence(final)
    desk_health={
        "status":"GENERATED",
        "generated_at":NOW.isoformat(),
        "horizon_days":7,
        "event_count":len(final),
        "live_count":live_count,
        "pending_settlement_count":pending_settlement,
        "publication_filters":dict(DESK_FILTER_STATS),
        "participant_history_freshness":participant_freshness,
        "high_line_under_evidence":list(high_line_under.values()),
        "prospective_poisson_shadow_coverage":virtual_meta.get("prospective_poisson_shadow_coverage",{}),
        "qualified_virtual_kickoff_window_minutes":QUALIFIED_VIRTUAL_KICKOFF_WINDOW_MINUTES,
        "virtual_market_rows_held_for_kickoff_window":DESK_FILTER_STATS["virtual_market_rows_held_for_kickoff_window"],
        "policy":"Virtual picks outside the next 60 minutes remain visible as research but cannot be currently qualified; the rolling board re-scores as settled results arrive. Past kickoff rows are removed from Upcoming unless still credibly live or inside the two-hour settlement-result grace. Archived evidence is not deleted. Under 6.5 and higher Under lines are surfaced for line-specific diagnostics; high VFootball Under lines require their own exact-line chronological sample before betting qualification.",
    }
    (DATA/"prediction_desk_health.json").write_text(json.dumps(desk_health,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    print(json.dumps(result["summary"],indent=2))

if __name__=="__main__":
    main()

# Rebuild the canonical board after correcting the publisher's stale concurrency test.