#!/usr/bin/env python3
"""Fast offline regressions for the tennis external-statistics model."""
import unittest
from datetime import datetime, timezone

from tennis_external_stats import elo_probability, name_key
from tennis_forward_window import apply_external_tennis_model


def player(name, elo, matches=20, last="20261220", last10="WWLWWLWWWL", form=0.7):
    return {
        "name": name, "elo": elo, "matches": matches, "wins": 12, "losses": matches - 12,
        "last_match_date": last, "last10": last10, "recent_win_rate_10": form,
        "recent_win_rate_20": form, "surface_matches": {},
        "service": {"stat_matches": 10, "service_points_won_pct": 0.62},
    }


class TennisExternalStatsTests(unittest.TestCase):
    def test_player_name_normalization_handles_accents_hyphens_and_spaces(self):
        self.assertEqual(name_key("Anna-Lena Friedsam"), name_key("Anna Lena Friedsam"))
        self.assertEqual(name_key("SoonWoo Kwon"), name_key("Soon Woo Kwon"))
        self.assertEqual(name_key("Elena-Gabriela Ruse"), name_key("Elena Gabriela Ruse"))
        self.assertEqual(name_key("João Sousa"), name_key("Joao Sousa"))

    def test_elo_probability_has_correct_direction_and_is_not_coin_flip_when_ratings_differ(self):
        self.assertGreater(elo_probability(1700, 1500), 0.5)
        self.assertLess(elo_probability(1400, 1600), 0.5)
        self.assertAlmostEqual(elo_probability(1500, 1500), 0.5)

    def test_missing_external_player_history_emits_no_pick(self):
        row = {
            "sport": "tennis", "league": "ATP", "player_1": "Known Player",
            "player_2": "Unknown Player", "start_time": "2027-01-02T10:00Z",
            "probabilities": {"p1": 0.5, "p2": 0.5}, "pick": "p1", "confidence": 0.5,
            "analytics": {"total_games": {"line": 22.5, "over": 0.7, "under": 0.3, "pick": "over"}},
        }
        report = {
            "players": {"ATP": {name_key("Known Player"): player("Known Player", 1650)}},
            "validation": {"ATP": {"passed": True}},
            "generated_at": "2027-01-01T00:00:00+00:00",
            "license": "test", "external_statistics_attribution": "test source",
        }
        apply_external_tennis_model(row, report)
        self.assertIsNone(row["pick"])
        self.assertIsNone(row["probabilities"]["p1"])
        self.assertFalse(row["betting_qualified"])
        self.assertIn("INSUFFICIENT", row["qualification_status"])

    def test_validated_match_history_can_clear_model_gate_but_not_current_market_gate(self):
        p1_name, p2_name = "Player Alpha", "Player Beta"
        row = {
            "sport": "tennis", "league": "ATP", "player_1": p1_name, "player_2": p2_name,
            "start_time": "2027-01-02T10:00Z", "surface": "Unknown",
            "analytics": {"total_games": {"line": 22.5}},
        }
        report = {
            "players": {"ATP": {
                name_key(p1_name): player(p1_name, 1775, matches=30),
                name_key(p2_name): player(p2_name, 1400, matches=30, form=0.3),
            }},
            "validation": {"ATP": {"passed": True, "sample_size": 1449, "accuracy": 0.64, "brier_score": 0.22}},
            "generated_at": "2027-01-01T00:00:00+00:00",
            "license": "test", "external_statistics_attribution": "test source",
        }
        apply_external_tennis_model(row, report)
        self.assertGreater(row["confidence"], 0.60)
        self.assertTrue(row["betting_qualified"])
        self.assertTrue(row["qualified_for_builder"])
        self.assertFalse(row["research_only"])
        self.assertFalse(row["live_eligible"])
        self.assertTrue(row["paper_only"])
        self.assertTrue(row["external_stats_model"]["status"] == "MODEL_GATE_PASSED")

    def test_failed_validation_never_promotes_a_match_to_selection(self):
        p1_name, p2_name = "Player Alpha", "Player Beta"
        row = {
            "sport": "tennis", "league": "WTA", "player_1": p1_name, "player_2": p2_name,
            "start_time": "2027-01-02T10:00Z", "surface": "Unknown", "analytics": {},
        }
        report = {
            "players": {"WTA": {
                name_key(p1_name): player(p1_name, 1775, matches=30),
                name_key(p2_name): player(p2_name, 1400, matches=30, form=0.3),
            }},
            "validation": {"WTA": {"passed": False, "sample_size": 100, "accuracy": 0.5, "brier_score": 0.25}},
            "generated_at": "2027-01-01T00:00:00+00:00",
            "license": "test", "external_statistics_attribution": "test source",
        }
        apply_external_tennis_model(row, report)
        self.assertFalse(row["betting_qualified"])
        self.assertFalse(row["qualified_for_builder"])
        self.assertTrue(row["research_only"])
        self.assertTrue(row["external_stats_model"]["selection_blockers"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
