#!/usr/bin/env python3
"""Rebuild the isolated 2026 National Youth Women's Football Games research projections.

Run from repository root:
  python scripts/national_youth_womens_games_2026.py
Writes data/national_youth_womens_games_2026_predictions.json.
Does not update production feeds and deliberately marks every projection non-publishable.
"""
import json, math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "national_youth_womens_games_2026_research.json"
OUT = ROOT / "data" / "national_youth_womens_games_2026_predictions.json"

def pmf(k, lam):
    return math.exp(-lam) * lam**k / math.factorial(k)

def predict(f, ratings):
    d = ratings[f["home"]] - ratings[f["away"]]
    total = 2.6 + min(.85, abs(d) / 500)
    gd = 1.8 * math.tanh(d / 250)
    lh, la = max(.2, (total + gd) / 2), max(.2, (total - gd) / 2)
    ph = pd = pa = 0.0
    mode = (0, 0, -1.0)
    for i in range(10):
        for j in range(10):
            p = pmf(i, lh) * pmf(j, la)
            if i > j: ph += p
            elif i == j: pd += p
            else: pa += p
            if p > mode[2]: mode = (i, j, p)
    under = sum(pmf(k, total) for k in range(3))
    over = 1 - under
    lean = f["home"] if ph >= pa else f["away"]
    top, gap = max(ph, pa), abs(ph-pa)
    win = lean if top >= .55 and gap >= .12 else "PASS — no strong winner signal"
    ou = "OVER 2.5" if over >= .55 else "UNDER 2.5" if under >= .55 else "PASS — O/U probability too close"
    return {**f, "home_rating":ratings[f["home"]], "away_rating":ratings[f["away"]],
        "expected_goals_home":round(lh,2), "expected_goals_away":round(la,2),
        "expected_total_goals":round(total,2), "most_likely_exact_score":f"{mode[0]}-{mode[1]}",
        "probability_home_win":round(ph,4), "probability_draw":round(pd,4), "probability_away_win":round(pa,4),
        "winner_lean":lean, "winner_lean_probability":round(top,4), "winner_call":win,
        "probability_over_2_5":round(over,4), "probability_under_2_5":round(under,4), "ou_2_5_lean":ou,
        "confidence":"LOW — provisional research prior", "odds_available":False, "market_probability":None,
        "value_edge":None, "publish_as_match_signal":False}

def main():
    d = json.loads(DATA.read_text(encoding="utf-8"))
    assert len(d["verified_current_tournament_results"]) == 4
    ratings = {k:v["rating"] for k,v in d["team_priors_before_opening_round_adjustment"].items()}
    for m in d["verified_current_tournament_results"]:
        delta = max(-28, min(28, (m["home_goals"] - m["away_goals"]) * 6))
        ratings[m["home"]] += delta
        ratings[m["away"]] -= delta
    rows = [predict(f, ratings) for f in d["scheduled_round_2_3_fixtures"]]
    output = {"meta":d["meta"], "model":d["forecast_method"], "updated_ratings":ratings,
              "forecasts":rows, "publishable":False}
    OUT.write_text(json.dumps(output, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(f"Wrote {OUT.relative_to(ROOT)} ({len(rows)} forecasts); no production feed was modified.")
if __name__ == "__main__": main()
