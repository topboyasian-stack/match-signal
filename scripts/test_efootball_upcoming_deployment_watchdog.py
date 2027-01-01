#!/usr/bin/env python3
"""Offline policy tests for eFootball Upcoming deployment freshness recovery."""
import unittest

from efootball_upcoming_deployment_watchdog import freshness_decision


class FreshnessDecisionTests(unittest.TestCase):
    def test_fresh_public_board_does_not_dispatch(self):
        self.assertEqual(freshness_decision(2.5), "CURRENT")

    def test_public_board_ahead_of_repo_does_not_dispatch(self):
        self.assertEqual(freshness_decision(-3.0), "CURRENT")

    def test_stale_board_with_active_promotion_waits(self):
        self.assertEqual(
            freshness_decision(24.0, active_run=True, latest_activity_age_minutes=30.0),
            "PROMOTION_ACTIVE",
        )

    def test_stale_board_respects_recent_run_cooldown(self):
        self.assertEqual(
            freshness_decision(24.0, latest_activity_age_minutes=8.0),
            "COOLDOWN",
        )

    def test_stale_board_dispatches_after_cooldown(self):
        self.assertEqual(
            freshness_decision(24.0, latest_activity_age_minutes=18.0),
            "DISPATCH_PROMOTION",
        )

    def test_stale_board_dispatches_when_no_promotion_history_exists(self):
        self.assertEqual(
            freshness_decision(12.0, latest_activity_age_minutes=None),
            "DISPATCH_PROMOTION",
        )

    def test_exact_stale_threshold_uses_recovery_path(self):
        self.assertEqual(
            freshness_decision(12.0, latest_activity_age_minutes=15.0),
            "DISPATCH_PROMOTION",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
