"""Walk-forward Virtual Lab model evaluation.

Time-safe O/U evaluation only. No user-reported tickets are read.
Compares SportyBet de-vig baseline, line-ladder Poisson, product prior,
and the participant-aware model on untouched chronological holdouts.
"""
from __future__ import annotations
import json, math, re
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/"data"
HISTORY=DATA/"virtual_lab_history.json"
OUTPUT=DATA/"virtual_lab_model_eval.json"
DEFAULT_LINES=(1.5,3.5,4.5)
HOLDOUT_FRACTION=.30
MIN_EVENT_HISTORY=8
MIN_PARTICIPANT_TOTAL_HISTORY=3
MIN_PARTICIPANT_HOLDOUT=20
MIN_HOLDOUT_ROWS=30
PRIOR_WEIGHT=.25
PAIR_WEIGHT=.25
MAX_PARTICIPANT_WEIGHT=.20
MAX_TOTAL_PARTICIPANT_WEIGHT=.15
EFOOTBALL_PRODUCTS={"efootball_gt","efootball_adriatic"}
EFOOTBALL_SHAPE_MIN_HISTORY=20
EFOOTBALL_SHAPE_FULL_HISTORY=60
EFOOTBALL_SHAPE_DECAY=60.0
EFOOTBALL_SHAPE_MAX_EVENTS=300

def ts(v):
    try:return datetime.fromisoformat(str(v).replace("Z","+00:00")).timestamp()
    except Exception:return float("inf")


def stable_participant_identity(product, value):
    import re
    s=" ".join(str(value or "").split()).strip()
    if not s:
        return ""
    product=str(product or "")
    if product.startswith("efootball"):
        m=re.search(r"\(([^()]+)\)\s*$",s)
        return m.group(1).strip() if m and m.group(1).strip() else ""
    if product in {"vfootball","zoom"}:
        return s
    return ""

def clamp(p):
    return max(.0005,min(.9995,float(p)))


def normalize_selection(value):
    """Return the canonical selected O/U side, or None for an unknown label."""
    side = str(value or "").strip().lower()
    if re.match(r"^(?:over|o)(?=$|[\s\d.])", side):
        return "over"
    if re.match(r"^(?:under|u)(?=$|[\s\d.])", side):
        return "under"
    return None


def poisson_over(lam,line):
    lam=max(.05,min(30.,float(lam)))
    k=math.floor(float(line))
    pmf=math.exp(-lam); cdf=pmf
    for i in range(1,k+1):
        pmf*=lam/i; cdf+=pmf
    return clamp(1-cdf)

def fit_lambda(points):
    """Coarse-to-fine ladder fit; preserve 0.01 resolution with fewer trials."""
    pts=[(float(line),clamp(float(prob))) for line,prob in points if line is not None and prob is not None]
    if not pts:return None
    def loss(lam):
        return sum((poisson_over(lam,line)-prob)**2 for line,prob in pts)/len(pts)
    best_lam,best_loss=5.0,float("inf")
    for i in range(25,2001,25):
        lam=i/100
        value=loss(lam)
        if value<best_loss:best_lam,best_loss=lam,value
    low=max(.25,best_lam-.30);high=min(20.0,best_lam+.30)
    for i in range(max(25,int(round(low*100))),min(2000,int(round(high*100)))+1):
        lam=i/100;value=loss(lam)
        if value<best_loss:best_lam,best_loss=lam,value
    return best_lam

def build_events(rows):
    groups={}
    for r in rows:
        if r.get("market")!="ou" or r.get("win") is None or r.get("line") is None:continue
        eid=str(r.get("event_id") or "")
        stamp=str(r.get("timestamp") or "")
        if not eid or not stamp:continue
        key=eid+"|"+stamp
        # Collector settlement history stores the scheduled kickoff in
        # "timestamp" and the original pre-event market capture in "captured_at".
        # Older records do not duplicate kickoff in a separate "start_time" field.
        g=groups.setdefault(key,{
            "key":key,"event_id":eid,"timestamp":stamp,"start_time":str(r.get("start_time") or stamp),
            "product":str(r.get("product") or "other"),
            "competition":str(r.get("competition") or "Unknown"),
            "home":str(r.get("participant_1") or ""),
            "away":str(r.get("participant_2") or ""),
            "rows":[],"total":None
        })
        g["rows"].append(r)
        if r.get("start_time"):
            g["start_time"] = str(r.get("start_time"))
        if g["total"] is None:
            m=str(r.get("score") or "").replace(" ","").split(":")
            if len(m)==2:
                try:g["total"]=float(m[0])+float(m[1])
                except Exception:pass
    events=[]
    for g in groups.values():
        if g["total"] is None:continue
        pts=[]
        for r in g["rows"]:
            p=r.get("model_prob")
            if p is None:continue
            try:p=float(p)
            except Exception:continue
            side=normalize_selection(r.get("selection"))
            if side is None:
                continue
            over=p if side=="over" else 1-p
            pts.append((float(r["line"]),clamp(over)))
        lam=fit_lambda(pts)
        if lam is not None:
            g["lambda"]=lam; events.append(g)
    return sorted(events,key=lambda e:ts(e["timestamp"]))

def product_prior(events, product, line, cutoff):
    eligible=[e for e in events if e["product"]==product and ts(e["timestamp"])<cutoff]
    decisive=[e for e in eligible if e["total"]!=line]
    if not decisive:return None
    over=sum(e["total"]>line for e in decisive)
    return (over+2)/(len(decisive)+4)

def efootball_shape_prob(events,event,line,poisson_prob):
    """Product-specific full-distribution O/U estimate for eFootball.

    Uses the settled total-goal distribution across earlier same-product events,
    with bounded recency weighting and Beta(2,2) shrinkage, then blends it with
    the event's line-ladder Poisson probability. The feature is time-safe: the
    current event is never included.
    """
    product=str(event.get("product") or "")
    if product not in EFOOTBALL_PRODUCTS:
        return poisson_prob,0.0,0.0
    cutoff=ts(event.get("timestamp"))
    prior=[e for e in events
           if e.get("product")==product and e.get("total") is not None
           and ts(e.get("timestamp"))<cutoff]
    if len(prior)<EFOOTBALL_SHAPE_MIN_HISTORY:
        return poisson_prob,0.0,0.0
    prior=prior[-EFOOTBALL_SHAPE_MAX_EVENTS:]
    weighted_over=0.0
    weighted_under=0.0
    used=0
    for age,e in enumerate(reversed(prior)):
        total=e.get("total")
        if total is None or total==line:
            continue
        w=math.exp(-age/EFOOTBALL_SHAPE_DECAY)
        if total>line:
            weighted_over+=w
        else:
            weighted_under+=w
        used+=1
    decisive_weight=weighted_over+weighted_under
    if decisive_weight<=0:
        return poisson_prob,0.0,0.0
    empirical=(weighted_over+2)/(decisive_weight+4)
    confidence=max(0.0,min(1.0,
        (decisive_weight-EFOOTBALL_SHAPE_MIN_HISTORY) /
        (EFOOTBALL_SHAPE_FULL_HISTORY-EFOOTBALL_SHAPE_MIN_HISTORY)
    ))
    shape_weight=.15+.30*confidence
    shape_prob=clamp((1-shape_weight)*poisson_prob+shape_weight*empirical)
    return shape_prob,decisive_weight,shape_weight

def participant_prior(events,event,line):
    cutoff=ts(event["timestamp"]); product=event["product"]
    names={stable_participant_identity(product,event["home"]).casefold(),stable_participant_identity(product,event["away"]).casefold()}-{""}
    prior=[e for e in events if e["product"]==product and ts(e["timestamp"])<cutoff and e["total"] is not None]
    entity=[e for e in prior if names & {stable_participant_identity(product,e["home"]).casefold(),stable_participant_identity(product,e["away"]).casefold()}]
    # Participant recurrence is identity-based, not opponent-based. Use prior actual
    # totals across all O/U lines to estimate P(total > current line).
    total_decisive=[e for e in entity if e["total"]!=line]
    if len(total_decisive)<MIN_PARTICIPANT_TOTAL_HISTORY:return None,0,0
    total_prob=(sum(e["total"]>line for e in total_decisive)+2)/(len(total_decisive)+4)
    weight=min(MAX_TOTAL_PARTICIPANT_WEIGHT,max(.05,(len(total_decisive)-2)/35))
    # If exact-line evidence is mature, blend it in as a secondary refinement.
    exact=[e for e in total_decisive if any(abs(float(rr.get("line"))-line)<1e-9 for rr in e.get("rows",[]))]
    exact_prob=None
    if len(exact)>=MIN_EVENT_HISTORY:
        exact_prob=(sum(e["total"]>line for e in exact)+2)/(len(exact)+4)
        total_prob=.65*total_prob+.35*exact_prob
    pair=[]
    a,b=stable_participant_identity(product,event["home"]).casefold(),stable_participant_identity(product,event["away"]).casefold()
    for e in prior:
        eh,ea=stable_participant_identity(product,e["home"]).casefold(),stable_participant_identity(product,e["away"]).casefold()
        if ((eh==a and ea==b) or (eh==b and ea==a)) and e["total"]!=line:pair.append(e)
    if len(pair)>=6:
        pp=(sum(e["total"]>line for e in pair)+2)/(len(pair)+4)
        total_prob=(1-PAIR_WEIGHT)*total_prob+PAIR_WEIGHT*pp
    return total_prob,weight,len(total_decisive)

def probs(events,event,row):
    line=float(row["line"])
    market=clamp(float(row["model_prob"]))
    pois=poisson_over(event["lambda"],line)
    prior=product_prior(events,event["product"],line,ts(event["timestamp"]))
    base=pois if prior is None else clamp((1-PRIOR_WEIGHT)*pois+PRIOR_WEIGHT*prior)
    shape_prob,shape_n,shape_weight=efootball_shape_prob(events,event,line,pois)
    core=shape_prob if event["product"] in EFOOTBALL_PRODUCTS and shape_n>0 else base
    part,pw,pn=participant_prior(events,event,line)
    combined=core if part is None else clamp((1-pw)*core+pw*part)
    return market,pois,base,core,combined,pn,shape_prob,shape_n,shape_weight

def metrics(rows,key):
    if not rows:return None
    b=sum((r["y"]-r[key])**2 for r in rows)/len(rows)
    ll=sum(-(r["y"]*math.log(clamp(r[key]))+(1-r["y"])*math.log(1-clamp(r[key]))) for r in rows)/len(rows)
    hit=sum((r[key]>=.5)==bool(r["y"]) for r in rows)/len(rows)
    # Reliability: equal-width probability bins, weighted by observations.
    bins=[]
    ece=0.
    for lo in [i/10 for i in range(10)]:
        bucket=[r for r in rows if lo<=r[key]<(lo+.1 if lo<.9 else 1.0001)]
        if bucket:
            mean=sum(r[key] for r in bucket)/len(bucket); obs=sum(r["y"] for r in bucket)/len(bucket)
            ece+=len(bucket)/len(rows)*abs(mean-obs)
    return {"n":len(rows),"brier":b,"log_loss":ll,"hit_rate":hit,"ece":ece}

def evaluate(events):
    outputs=[]
    for i,event in enumerate(events):
        prior=events[:i]
        for row in event["rows"]:
            if row.get("win") is None or row.get("model_prob") is None:continue
            selection=normalize_selection(row.get("selection"))
            if selection is None:
                continue
            market,pois,base,core,combined,pn,shape_prob,shape_n,shape_weight=probs(prior,event,row)
            # Convert all observations to the probability of the selected side.
            inv=selection=="under"
            y=1 if bool(row["win"]) else 0
            outputs.append({
                "event_key":event["key"],"event_id":event["event_id"],"timestamp":event["timestamp"],
                "start_time":event.get("start_time"),"product":event["product"],"competition":event["competition"],
                "selection":selection,
                "line":float(row["line"]),"participant_active":pn>=MIN_EVENT_HISTORY,
                "y":y,
                "market":1-market if inv else market,
                "poisson":1-pois if inv else pois,
                "poisson_prior":1-base if inv else base,
                "efootball_shape":1-shape_prob if inv else shape_prob,
                "participant_model":1-combined if inv else combined,
                "participant_n":pn,
                "efootball_shape_n":shape_n,
                "efootball_shape_weight":shape_weight
            })
    return outputs

def selection_line_key(row):
    """Canonical side + exact line key for product-scoped holdout evidence."""
    selection = normalize_selection(row.get("selection"))
    try:
        line = float(row.get("line"))
    except (TypeError, ValueError):
        return None
    if selection not in {"over", "under"} or not math.isfinite(line):
        return None
    return f"{'o' if selection == 'over' else 'u'}{line:g}"


def rows_with_selection_line_key(rows):
    """Copy scored rows with a side-and-line key for exact product/market validation."""
    out = []
    for row in rows:
        key = selection_line_key(row)
        if key:
            item = dict(row)
            item["selection_line"] = key
            out.append(item)
    return out


def holdout_prediction_rows(scored, hold_keys):
    """Export exact eFootball holdout forecasts for same-fixture audit joins.

    Only the predeclared untouched holdout is exported. Values are the forecasts
    generated by the strict chronological evaluator, not fitted on the target event.
    """
    fields = (
        "event_key", "event_id", "timestamp", "start_time", "product", "competition",
        "selection", "line", "y", "market", "poisson", "poisson_prior",
        "efootball_shape", "participant_model",
    )
    return [
        {field: row.get(field) for field in fields}
        for row in scored
        if row.get("event_key") in hold_keys and row.get("product") in EFOOTBALL_PRODUCTS
    ]


def grouped(rows, field):
    out={}
    for r in rows:out.setdefault(r[field],[]).append(r)
    return out

def evaluate_participant_feature_gate(participant_metrics, holdout_rows, participant_rows):
    """Promote participant recurrence only when it beats the strongest base variant.

    Metrics must be computed on the same untouched participant-active holdout rows.
    Comparing against the market alone is insufficient: a participant overlay can
    beat that weak baseline while still degrading the validated Poisson model.
    """
    required_rows = (
        int(holdout_rows or 0) >= MIN_HOLDOUT_ROWS
        and int(participant_rows or 0) >= MIN_PARTICIPANT_HOLDOUT
    )
    participant = (participant_metrics or {}).get("participant_model")
    baselines = {}
    for name in ("poisson", "poisson_prior", "efootball_shape"):
        item = (participant_metrics or {}).get(name)
        if not isinstance(item, dict):
            continue
        try:
            n = int(item.get("n") or 0)
            brier = float(item["brier"])
            log_loss = float(item["log_loss"])
            ece = float(item["ece"])
        except (KeyError, TypeError, ValueError):
            continue
        if n >= MIN_HOLDOUT_ROWS and all(math.isfinite(v) for v in (brier, log_loss, ece)):
            baselines[name] = {"n": n, "brier": brier, "log_loss": log_loss, "ece": ece}
    try:
        pmetrics = {
            "n": int(participant.get("n") or 0),
            "brier": float(participant["brier"]),
            "log_loss": float(participant["log_loss"]),
            "ece": float(participant["ece"]),
        } if isinstance(participant, dict) else None
    except (KeyError, TypeError, ValueError):
        pmetrics = None
    baselines = {k: v for k, v in baselines.items() if all(math.isfinite(vv) for vv in (v["brier"], v["log_loss"], v["ece"]))}
    if not required_rows or pmetrics is None or pmetrics["n"] < MIN_PARTICIPANT_HOLDOUT or not baselines:
        return {
            "pass": False,
            "baseline_variant": None,
            "baseline_metrics": None,
            "participant_metrics": pmetrics,
            "reason": "insufficient untouched participant holdout or valid baseline metrics",
        }
    baseline_name, baseline = min(baselines.items(), key=lambda item: (item[1]["brier"], item[1]["log_loss"]))
    improves_brier = pmetrics["brier"] < baseline["brier"]
    improves_log_loss = pmetrics["log_loss"] < baseline["log_loss"]
    calibrated = pmetrics["ece"] <= baseline["ece"] + 0.02
    passed = improves_brier and improves_log_loss and calibrated
    return {
        "pass": passed,
        "baseline_variant": baseline_name,
        "baseline_metrics": baseline,
        "participant_metrics": pmetrics,
        "thresholds": {
            "brier_must_improve": True,
            "log_loss_must_improve": True,
            "maximum_ece_increase": 0.02,
            "minimum_untouched_holdout_rows": MIN_HOLDOUT_ROWS,
            "minimum_untouched_participant_rows": MIN_PARTICIPANT_HOLDOUT,
        },
        "reason": (
            "participant model improves both Brier and log loss over the strongest base variant"
            if passed else
            "participant feature does not improve both losses over the strongest base variant, or worsens calibration"
        ),
    }


def main():
    history=json.loads(HISTORY.read_text()) if HISTORY.exists() else []
    rows=[r for r in history if isinstance(r,dict) and r.get("market")=="ou" and r.get("win") is not None]
    # Evaluate every settled O/U line with enough observations instead of a
    # hard-coded half-line subset. This lets the model validate the actual
    # SportyBet ladder (including integer lines) without inventing probabilities
    # for lines that have never been observed.
    observed_lines=sorted({float(r.get("line")) for r in rows if r.get("line") is not None})
    evaluation_lines=tuple(observed_lines) if observed_lines else DEFAULT_LINES
    events=build_events(rows)
    cut=max(1,int(len(events)*(1-HOLDOUT_FRACTION)))
    hold_keys={e["key"] for e in events[cut:]}
    scored=evaluate(events)
    hold=[r for r in scored if r["event_key"] in hold_keys]
    participant_hold=[r for r in hold if r["participant_active"]]
    variants=["market","poisson","poisson_prior","efootball_shape","participant_model"]
    all_metrics={k:metrics(scored,k) for k in variants}
    hold_metrics={k:metrics(hold,k) for k in variants}
    part_metrics={k:metrics(participant_hold,k) for k in variants}
    def table(field, values):
        out={}
        for key,subset in grouped(hold,field).items():
            out[str(key)]={k:metrics(subset,k) for k in variants}
        return out

    def nested_table(primary_field, secondary_field, source_rows):
        """Diagnostic matrix used to isolate product-specific degradation without changing gates."""
        out={}
        for primary, subset in grouped(source_rows, primary_field).items():
            bucket={}
            for secondary, rows2 in grouped(subset, secondary_field).items():
                bucket[str(secondary)]={k:metrics(rows2,k) for k in variants}
            out[str(primary)]=bucket
        return out
    # Compare the participant overlay to the strongest pre-declared base model
    # on the same untouched participant-active holdout rows, not to the weaker
    # all-row market baseline.
    participant_gate = evaluate_participant_feature_gate(
        part_metrics, len(hold), len(participant_hold)
    )
    participant_pass = bool(participant_gate["pass"])
    line_reports={}
    for line in evaluation_lines:
        subset=[r for r in hold if r["line"]==line]
        line_reports[str(line)]={"holdout":{k:metrics(subset,k) for k in variants},
                                 "participant_holdout_n":sum(r["participant_active"] for r in subset)}
    out={
      "generated_at":datetime.now(timezone.utc).isoformat(),
      "method":"strict chronological walk-forward; each scored event only sees earlier settled events",
      "source_contract":"automatic SportyBet result history only; user-reported tickets excluded",
      "history_rows":len(history),"ou_rows":len(rows),"events":len(events),"evaluation_lines":list(evaluation_lines),
      "holdout":{"fraction":HOLDOUT_FRACTION,"events":len(events)-cut,"rows":len(hold),"participant_rows":len(participant_hold)},
      "variants":{
        "market":"SportyBet de-vig probability",
        "poisson":"O/U line-ladder Poisson fit",
        "poisson_prior":"Poisson + same-product historical prior with Beta(2,2) shrinkage",
        "participant_model":"Poisson + product prior + same-product participant recurrence with exact-pair evidence and shrinkage"
      },
      "all":all_metrics,"holdout_metrics":hold_metrics,
      "participant_holdout_metrics":part_metrics,
      "holdout_scored_predictions":holdout_prediction_rows(scored,hold_keys),
      "by_product":table("product",hold),
      "by_competition":table("competition",hold),
      "by_line":line_reports,
      "by_product_competition":nested_table("product","competition",hold),
      "by_product_line":nested_table("product","line",hold),
      "by_product_selection":nested_table("product","selection",hold),
      # This is the exact schema consumed by Unified Upcoming's per-line/direction gate.
      "by_product_selection_line":nested_table("product","selection_line",rows_with_selection_line_key(hold)),
      "efootball_gt_diagnostics":{
        "competition":nested_table("competition","line",[r for r in hold if r["product"]=="efootball_gt"]),
        "line":{str(line):{variant:metrics([r for r in hold if r["product"]=="efootball_gt" and r["line"]==line],variant) for variant in variants} for line in evaluation_lines},
        "selection":nested_table("selection_line","line",rows_with_selection_line_key([r for r in hold if r["product"]=="efootball_gt"]))
      },
      "participant_feature_gate":{
        "minimum_participant_total_history":MIN_PARTICIPANT_TOTAL_HISTORY,
        "minimum_exact_line_history":MIN_EVENT_HISTORY,
        "minimum_untouched_participant_rows":MIN_PARTICIPANT_HOLDOUT,
        "minimum_untouched_rows":MIN_HOLDOUT_ROWS,
        **participant_gate,
      },
      "line_scope_policy":{"mode":"observed_history_lines","default_lines":list(DEFAULT_LINES),"current_feed_lines_are_not_promoted_without_settled_history":True},
      "paper_only":True
    }
    # Atomic replacement keeps a time-limited evaluation from truncating the
    # last complete report if the runner is terminated during JSON serialization.
    temporary_output=OUTPUT.with_suffix(OUTPUT.suffix+".tmp")
    temporary_output.write_text(json.dumps(out,indent=2)+"\n")
    temporary_output.replace(OUTPUT)
    # Keep Actions logs concise; the complete evaluation belongs in the JSON
    # artifact, not megabytes of repeated console output.
    print(json.dumps({
      "generated_at":out["generated_at"],
      "history_rows":out["history_rows"],
      "ou_rows":out["ou_rows"],
      "events":out["events"],
      "holdout":out["holdout"],
      "holdout_scored_predictions":len(out["holdout_scored_predictions"]),
      "participant_feature_gate_pass":out["participant_feature_gate"]["pass"],
      "paper_only":out["paper_only"],
    },sort_keys=True))

if __name__=="__main__":main()
