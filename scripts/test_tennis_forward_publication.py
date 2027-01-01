#!/usr/bin/env python3
"""Guard the tennis forward publisher against non-fast-forward data loss.

This is a workflow-contract regression test: a valid discovery run must retry
against the newest main feed after another automation writer publishes first.
"""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "tennis-forward-window.yml"


class TennisForwardPublicationTests(unittest.TestCase):
    def test_publication_rebuilds_from_latest_main_inside_each_retry(self):
        source = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("for attempt in 1 2 3 4 5; do", source)
        fetch = source.index("git fetch origin main", source.index("for attempt in 1 2 3 4 5; do"))
        reset = source.index("git reset --hard origin/main", fetch)
        snapshot = source.index("git show origin/main:data/predictions.json > /tmp/pre_window_latest.json", reset)
        generate = source.index("python scripts/tennis_forward_window.py", snapshot)
        merge = source.index(
            "python scripts/merge_generated_feed.py /tmp/pre_window_latest.json data/predictions.json",
            generate,
        )
        stats_refresh = source.index("python scripts/tennis_external_stats.py", reset)
        market_refresh = source.index("python scripts/enrich_sportybet_odds.py", generate)
        stage = source.index("git add data/predictions.json data/tennis_forward_status.json data/tennis_external_stats.json data/sportybet_odds_snapshot.json", merge)
        self.assertLess(reset, stats_refresh)
        self.assertLess(stats_refresh, generate)
        self.assertLess(generate, market_refresh)
        self.assertLess(market_refresh, merge)
        push = source.index("if git push origin main; then", stage)
        retry = source.index("sleep $((attempt * 2))", push)
        self.assertLess(fetch, reset)
        self.assertLess(reset, snapshot)
        self.assertLess(snapshot, generate)
        self.assertLess(generate, merge)
        self.assertLess(merge, stage)
        self.assertLess(stage, push)
        self.assertLess(push, retry)

    def test_merge_or_generator_changes_trigger_a_publication_run(self):
        source = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("push:", source)
        self.assertIn("'.github/workflows/tennis-forward-window.yml'", source)
        self.assertIn("'scripts/tennis_forward_window.py'", source)
        self.assertIn("'scripts/tennis_external_stats.py'", source)
        self.assertIn("'scripts/enrich_sportybet_odds.py'", source)
        self.assertIn("'scripts/test_tennis_external_stats.py'", source)
        self.assertIn("'scripts/test_tennis_market_value.py'", source)
        self.assertIn("python scripts/test_tennis_market_value.py", source)
        self.assertIn("'scripts/merge_generated_feed.py'", source)

    def test_failed_push_does_not_silently_end_successfully(self):
        source = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("main moved during tennis publication", source)
        self.assertIn("Failed to publish tennis forward-window data after five attempts.", source)
        self.assertIn("exit 1", source)

    def test_health_and_upcoming_rebuild_after_tennis_forward_publication(self):
        workflows = [
            ROOT / ".github" / "workflows" / "autopilot-refresh.yml",
            ROOT / ".github" / "workflows" / "unified-upcoming.yml",
        ]
        for path in workflows:
            with self.subTest(workflow=path.name):
                source = path.read_text(encoding="utf-8")
                workflow_run = source.split("workflow_run:", 1)[1].split("  schedule:", 1)[0]
                self.assertIn('"Match Signal Tennis Forward Window"', workflow_run)

    def test_unified_board_publishes_generated_desk_health_in_all_commit_paths(self):
        source = (ROOT / ".github" / "workflows" / "unified-upcoming.yml").read_text(encoding="utf-8")
        add_lines = [line for line in source.splitlines() if "git add data/unified_upcoming.json" in line]
        self.assertGreaterEqual(len(add_lines), 2, "normal publication and conflict-retry paths should both stage the board")
        for line in add_lines:
            with self.subTest(add_line=line):
                self.assertIn("data/prediction_desk_health.json", line)

    def test_draw_type_metadata_overrides_a_broad_source_endpoint(self):
        import sys
        sys.path.insert(0, str(ROOT / "scripts"))
        from predict_today import infer_tennis_tour

        self.assertEqual(
            infer_tennis_tour({"draw_type": "Women's Singles", "tournament_name": "Brisbane"}, "ATP", {}),
            "WTA",
        )
        self.assertEqual(
            infer_tennis_tour({"draw_type": "Men's Singles", "tournament_name": "Brisbane"}, "WTA", {}),
            "ATP",
        )

    def test_existing_rows_are_reclassified_only_with_explicit_tour_identity(self):
        generator = (ROOT / "scripts" / "tennis_forward_window.py").read_text(encoding="utf-8")
        merger = (ROOT / "scripts" / "merge_generated_feed.py").read_text(encoding="utf-8")
        self.assertIn('"tour_identity_corrected": True', generator)
        self.assertIn('"reclassified_existing": 0', generator)
        self.assertIn('coverage.get("tour_identity_corrected") is True', merger)
        self.assertIn('coverage.get("external_stats_refreshed") is True', merger)

    def test_both_tours_are_visible_but_wta_and_low_confidence_rows_stay_watch_only(self):
        predictor = (ROOT / "scripts" / "predict_today.py").read_text(encoding="utf-8")
        runner = (ROOT / "scripts" / "run_pipeline.py").read_text(encoding="utf-8")
        production = (ROOT / "scripts" / "production_pipeline.py").read_text(encoding="utf-8")
        generator = (ROOT / "scripts" / "tennis_forward_window.py").read_text(encoding="utf-8")

        self.assertIn('TENNIS_LEAGUES = {"ATP": "atp", "WTA": "wta"}', predictor)
        self.assertIn('TENNIS_LEAGUES = {"ATP", "WTA"}', production)
        self.assertIn('def fetch_current_predictions(history=None, include_watch=True):', runner)
        self.assertIn('if tour == "WTA":', runner)
        self.assertIn('"TENNIS_WTA_RESEARCH_ONLY_NOT_QUALIFIED"', runner)
        self.assertIn('"scope": "ATP + WTA singles; ATP calibrated, WTA research-only"', generator)
        self.assertIn('"TENNIS_FORWARD_WATCH_NOT_QUALIFIED"', generator)
        self.assertIn('"qualified_for_builder"] = False', predictor)
        self.assertIn('"qualification_status"] = qualification_status', predictor)


if __name__ == "__main__":
    unittest.main(verbosity=2)
