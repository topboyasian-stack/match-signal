#!/usr/bin/env python3
"""Regression tests for current tennis winner market value handoff."""
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
market = runpy.run_path(str(ROOT / "scripts" / "enrich_sportybet_odds.py"))
apply_value = market["apply_tennis_winner_value"]


def approx(a, b, tol=1e-5):
    assert abs(float(a) - float(b)) <= tol, f"{a} != {b}"


def test_value_edge_is_no_vig_and_uses_picked_side_price():
    row = {
        "sport": "tennis",
        "pick": "p1",
        "probabilities": {"p1": 0.7489, "p2": 0.2511},
    }
    result = apply_value(
        row,
        {"p1": 1.46, "p2": 2.80, "market_id": "186", "market": "Winner"},
        "2027-01-01T11:10:43+00:00",
    )
    fair_p1 = (1 / 1.46) / ((1 / 1.46) + (1 / 2.80))
    expected_edge = 0.7489 - fair_p1
    expected_ev = 0.7489 * 1.46 - 1
    approx(row["market_edge_vs_bookmaker"] if "market_edge_vs_bookmaker" in row else row["model_edge_vs_market"], expected_edge)
    approx(row["expected_value"], expected_ev)
    assert result["value_signal"] is True
    assert row["market_insights"]["snapshot_at"] == "2027-01-01T11:10:43+00:00"
    assert row["market_insights"]["winner_value_signal"] is True
    assert row["market_insights"]["winner"]["p1_fair_probability"] < row["market_insights"]["winner"]["model_p1_probability"]


def test_no_price_never_keeps_a_stale_value_signal():
    row = {
        "sport": "tennis", "pick": "p1",
        "probabilities": {"p1": 0.8, "p2": 0.2},
        "model_edge_vs_market": 0.2, "model_edge": 0.2, "expected_value": 0.4,
        "market_insights": {"snapshot_at": "2027-01-01T00:00:00+00:00", "winner_value_signal": True},
    }
    result = apply_value(row, None, "2027-01-01T11:10:43+00:00")
    assert result is None
    assert row["model_edge_vs_market"] is None
    assert row["model_edge"] is None
    assert row["expected_value"] is None
    assert row["market_insights"]["snapshot_at"] is None
    assert row["market_insights"]["winner_value_signal"] is False


def test_weak_edge_or_expected_value_does_not_pass_value_signal():
    row = {"sport": "tennis", "pick": "p1", "probabilities": {"p1": 0.66, "p2": 0.34}}
    # Model p1 is only marginally ahead of the no-vig market and EV is negative.
    result = apply_value(
        row,
        {"p1": 1.45, "p2": 2.70, "market_id": "186", "market": "Winner"},
        "2027-01-01T11:10:43+00:00",
    )
    assert result["edge"] < 0.035 or result["expected_value"] < 0.05
    assert result["value_signal"] is False
    assert row["market_insights"]["winner_value_signal"] is False


test_value_edge_is_no_vig_and_uses_picked_side_price()
test_no_price_never_keeps_a_stale_value_signal()
test_weak_edge_or_expected_value_does_not_pass_value_signal()
print("Tennis winner market edge/EV handoff regressions passed.")
