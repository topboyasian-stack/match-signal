from pathlib import Path
import textwrap
import unittest

ROOT = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0, str(ROOT / "scripts"))
from system_health_audit_lib import nba_live_observation_health_summary, virtual_live_health_summary
WATCHDOG = (ROOT / ".github/workflows/automation_watchdog.yml").read_text(encoding="utf-8")
RESEARCH = (ROOT / ".github/workflows/efootball-market-research-schedule.yml").read_text(encoding="utf-8")
PAGES = (ROOT / ".github/workflows/cloudflare-pages.yml").read_text(encoding="utf-8")
NBA_SETTLEMENT = (ROOT / ".github/workflows/nba-totals-settlement.yml").read_text(encoding="utf-8")
NBA_RECORDER = (ROOT / ".github/workflows/nba-live-observation.yml").read_text(encoding="utf-8")
NBA_CAPTURE = (ROOT / ".github/workflows/nba-totals-price-capture.yml").read_text(encoding="utf-8")


class EfootballResearchRecoveryTests(unittest.TestCase):
    def test_virtual_live_source_cannot_be_marked_fresh_by_downstream_refresh(self):
        check, issues = virtual_live_health_summary(
            {"status": "LIVE", "events_count": 20}, 4.0
        )
        self.assertEqual(check["status"], "STALE")
        self.assertEqual(issues[0]["code"], "VIRTUAL_LIVE_FEED_STALE")

    def test_nba_observation_recorder_staleness_is_visible(self):
        check, issues = nba_live_observation_health_summary(
            {"games": {}}, 1.0
        )
        self.assertEqual(check["status"], "STALE")
        self.assertEqual(issues[0]["code"], "NBA_LIVE_OBSERVATION_STALE")

    def test_schedules_are_registered_on_staggered_offset_cadences(self):
        self.assertIn("cron: '3,13,23,33,43,53 * * * *'", WATCHDOG)
        self.assertIn("cron: '2,12,22,32,42,52 * * * *'", (ROOT / ".github/workflows/qualified-best-health-watch-v2.yml").read_text(encoding="utf-8"))
        self.assertIn("cron: '9,24,39,54 * * * *'", RESEARCH)

    def test_research_archive_publish_retries_are_bounded(self):
        self.assertIn("for attempt in $(seq 1 6); do", RESEARCH)
        self.assertIn("timeout 10s git push origin main", RESEARCH)
        self.assertIn("sleep 2", RESEARCH)
        self.assertIn("no force-push was used", RESEARCH)

    def test_research_workflow_is_monitored_separately(self):
        self.assertIn("Isolated eFootball Winner and BTTS Market Research", WATCHDOG)
        self.assertIn('"Match Signal Virtual Lab Collector"', RESEARCH,
                      "Refresh performance reports after the collector publishes a new chronological model evaluation")
        self.assertIn("github.event.workflow_run.conclusion == 'success'", RESEARCH,
                      "Only process the new model evaluation after a successful collector run")
        self.assertIn("efootball_market_archive_age_minutes", WATCHDOG)
        self.assertIn("efootball_collector_age_minutes", WATCHDOG)
        self.assertIn("EFOOTBALL_RESEARCH_MAX_AGE_MINUTES = 30", WATCHDOG)
        self.assertIn("EFOOTBALL_RESEARCH_DISPATCH_COOLDOWN_MINUTES = 15", WATCHDOG)
        self.assertIn("MISSING_SCHEDULED_RUN", WATCHDOG)
        self.assertIn("efootball_research_schedule_fallback_needed", WATCHDOG)
        self.assertIn("efootball_research_scheduled_age_minutes", WATCHDOG)
        self.assertIn("efootball_research_last_success_age_minutes", WATCHDOG)
        self.assertIn("suppressed_recent_success", WATCHDOG)
        self.assertIn("efootball_market_research_freshness_status", WATCHDOG)

    def test_odds_builder_stale_recovery_matches_15_minute_cadence(self):
        self.assertIn("ODDS_BUILDER_MAX_AGE_MINUTES = 25", WATCHDOG)
        self.assertIn("if odds_age_minutes > ODDS_BUILDER_MAX_AGE_MINUTES and not active('odds_builder.yml'):", WATCHDOG)
        self.assertNotIn("if odds_age > 8 and not active('odds_builder.yml'):", WATCHDOG)
        self.assertIn("'odds_builder_age_minutes': odds_age_minutes", WATCHDOG)

    def test_nba_recorder_refreshes_after_board_audit_without_a_workflow_loop(self):
        self.assertIn('"Match Signal Unified Upcoming Board"', NBA_RECORDER)
        board_workflow = (ROOT / ".github/workflows/unified-upcoming.yml").read_text(encoding="utf-8")
        trigger_block = board_workflow.split("  workflow_run:", 1)[1].split("  schedule:", 1)[0]
        self.assertNotIn('"Match Signal NBA In-Game Behavior Recorder"', trigger_block,
                         "The board must not recursively rerun because the recorder completed.")

    def test_nba_price_capture_runs_after_model_refresh_without_board_builder_loop(self):
        # Capture deliberately has no workflow_run trigger. Live Expansion performs a
        # source-hash handoff after publishing predictions, preventing duplicate quote
        # revisions and keeping scheduled capture isolated from event-driven recovery.
        self.assertNotIn("workflow_run:", NBA_CAPTURE,
                         "Do not add a direct capture workflow_run trigger; use the guarded source-hash handoff.")
        self.assertNotIn('"Match Signal Unified Upcoming Board"', NBA_CAPTURE,
                         "Board completions do not change NBA predictions; avoid duplicate quote revisions.")
        self.assertNotIn('"Match Signal Odds Builder"', NBA_CAPTURE)
        self.assertNotIn('"Deploy Match Signal to Cloudflare Pages"', NBA_CAPTURE)
        self.assertIn("cron: '2,12,22,32,42,52 * * * *'", NBA_CAPTURE)
        self.assertIn("nba-totals-price-capture-", NBA_CAPTURE)
        self.assertIn("github.event_name == 'schedule' && 'scheduled' || 'event-driven'", NBA_CAPTURE)

        live_expansion_workflow = (ROOT / ".github/workflows/live-expansion.yml").read_text(encoding="utf-8")
        self.assertIn("Revalidate prediction-source hash and dispatch exact SportyBet market-225 capture",
                      live_expansion_workflow)
        self.assertIn("gh workflow run nba-totals-price-capture.yml --ref main", live_expansion_workflow)
        self.assertIn("prediction_source_sha256", live_expansion_workflow)
        self.assertIn("hashlib.sha256", live_expansion_workflow)
        self.assertIn("Latest capture already matches the published NBA prediction source; no duplicate capture dispatched.",
                      live_expansion_workflow)

        board_workflow = (ROOT / ".github/workflows/unified-upcoming.yml").read_text(encoding="utf-8")
        trigger_block = board_workflow.split("  workflow_run:", 1)[1].split("  schedule:", 1)[0]
        self.assertNotIn('"NBA totals SportyBet market-225 price capture"', trigger_block,
                         "The capture must never recursively trigger another board rebuild.")

    def test_stale_virtual_and_nba_live_sources_have_bounded_recovery(self):
        self.assertIn('"Match Signal Odds Builder"', WATCHDOG)
        self.assertIn('"Match Signal NBA In-Game Behavior Recorder"', WATCHDOG)
        self.assertIn("VIRTUAL_LIVE_MAX_AGE_MINUTES = 30", WATCHDOG)
        self.assertIn("NBA_LIVE_MAX_AGE_MINUTES = 15", WATCHDOG)
        self.assertIn("LIVE_FEED_DISPATCH_COOLDOWN_MINUTES = 10", WATCHDOG)
        self.assertIn("virtual-lab-live-sync-heartbeat.yml", WATCHDOG)
        self.assertIn("nba-live-observation.yml", WATCHDOG)
        self.assertIn("import gzip, json, os, subprocess", WATCHDOG)
        self.assertIn("nba_live = load('data/nba_live_observations.json.gz')", WATCHDOG)
        self.assertIn("nba_live = load('data/nba_live_observations.json')", WATCHDOG,
                      "Keep legacy JSON fallback while using the compressed recorder archive first.")
        self.assertIn("Path('data/automation_health.json')", WATCHDOG)
        self.assertNotIn("python scripts/system_health_audit.py", WATCHDOG,
                         "Watchdog must not overwrite the board's shared health artifact.")


    def test_collector_recovery_uses_the_same_30_minute_participant_freshness_limit(self):
        self.assertIn("data/virtual_lab_participant_lifecycle.json", WATCHDOG)
        self.assertIn("data/virtual_lab_model_eval.json", WATCHDOG)
        self.assertIn("VIRTUAL_LAB_COLLECTOR_MAX_AGE_MINUTES = 30", WATCHDOG)
        self.assertIn("virtual_lab_participant_history_age_minutes = round(max(", WATCHDOG)
        self.assertIn("if virtual_lab_participant_history_age_minutes > VIRTUAL_LAB_COLLECTOR_MAX_AGE_MINUTES:", WATCHDOG)
        self.assertNotIn("if virtual_status_age > 1:", WATCHDOG,
                         "Collector recovery must not wait an extra 30 minutes after the board marks history stale.")

    def test_stale_virtual_lab_collector_replaces_a_stuck_active_run(self):
        self.assertIn("VIRTUAL_LAB_COLLECTOR_STALE_RUN_MAX_AGE_MINUTES = 25", WATCHDOG)
        self.assertIn("VIRTUAL_LAB_COLLECTOR_STALE_QUEUE_MAX_AGE_MINUTES = 10", WATCHDOG)
        self.assertIn("virtual_collector_active_runs", WATCHDOG)
        self.assertIn("stale_virtual_collector_runs", WATCHDOG)
        self.assertIn("gh', 'run', 'cancel", WATCHDOG)
        self.assertIn("recover_stale_virtual_lab_collector", WATCHDOG)
        self.assertIn("virtual_lab_collector_recovery_status", WATCHDOG)
        self.assertIn("virtual_lab_collector_active_run_age_minutes", WATCHDOG)
        self.assertIn("a newer collector run is still active", WATCHDOG)

    def test_stale_nba_totals_ledger_has_bounded_recovery(self):
        self.assertIn("NBA_TOTALS_LEDGER_MAX_AGE_MINUTES = 30", WATCHDOG)
        self.assertIn("NBA_TOTALS_LEDGER_STALE_QUEUE_MAX_AGE_MINUTES = 10", WATCHDOG)
        self.assertIn("NBA_TOTALS_LEDGER_STALE_RUN_MAX_AGE_MINUTES = 15", WATCHDOG)
        self.assertIn("recover_stale_nba_totals_ledger", WATCHDOG)
        self.assertIn("cancel_stale_nba_totals_settlement_run", WATCHDOG)
        self.assertIn("'nba_totals_ledger_recovery_status': nba_totals_ledger_recovery_status", WATCHDOG)

    def test_nba_totals_capture_staleness_has_bounded_recovery_and_run_evidence(self):
        self.assertIn("nba_totals_capture_status = load('data/nba_totals_price_capture_status.json')", WATCHDOG)
        self.assertIn("NBA_TOTALS_CAPTURE_MAX_AGE_MINUTES = 15", WATCHDOG)
        self.assertIn("nba_totals_capture_age_minutes = minutes_since(nba_totals_capture_status.get('checked_at'))", WATCHDOG)
        self.assertIn("recent_runs(\n              'nba-totals-price-capture.yml', 30", WATCHDOG)
        self.assertIn("recover_stale_nba_totals_capture", WATCHDOG)
        self.assertIn("nba_totals_capture_recovery_status", WATCHDOG)
        self.assertIn("'nba_totals_capture_latest_run_id':", WATCHDOG)
        self.assertIn("nba_totals_capture_active_run_age_minutes", WATCHDOG)
        self.assertIn("nba_totals_capture_dispatch_age_minutes", WATCHDOG)
        self.assertIn("['gh', 'workflow', 'run', 'nba-totals-price-capture.yml', '--ref', 'main']", WATCHDOG)
        self.assertIn("'nba_totals_capture_max_age_minutes': NBA_TOTALS_CAPTURE_MAX_AGE_MINUTES", WATCHDOG)
        self.assertIn("NBA_TOTALS_CAPTURE_DISPATCH_COOLDOWN_MINUTES = 10", WATCHDOG)

    def test_nba_settlement_heartbeat_and_ledger_publication_are_recoverable(self):
        self.assertIn("cron: '10,25,40,55 * * * *'", NBA_SETTLEMENT)
        self.assertIn("for attempt in 1 2 3 4 5; do", NBA_SETTLEMENT)
        self.assertIn("git reset --hard origin/main", NBA_SETTLEMENT)
        self.assertIn("A newer/equal ledger is already published; preserving it.", NBA_SETTLEMENT)
        self.assertIn("if git push origin HEAD:main; then", NBA_SETTLEMENT)
        self.assertIn("nba_totals_ledger_age_minutes", WATCHDOG)

    def test_stale_or_stuck_unified_upcoming_has_bounded_recovery(self):
        self.assertIn("UNIFIED_UPCOMING_MAX_AGE_MINUTES = 15", WATCHDOG)
        self.assertIn("UNIFIED_UPCOMING_DISPATCH_COOLDOWN_MINUTES = 10", WATCHDOG)
        self.assertIn("UNIFIED_UPCOMING_STALE_RUN_MAX_AGE_MINUTES = 40", WATCHDOG)
        self.assertIn("gh', 'run', 'cancel", WATCHDOG)
        self.assertIn("unified_upcoming_dispatch_age_minutes", WATCHDOG)
        self.assertIn("unified_upcoming_active_run_age_minutes", WATCHDOG)
        self.assertIn("unified_upcoming_refresh_status", WATCHDOG)
        self.assertIn("a newer Virtual Lab snapshot is waiting for board publication", WATCHDOG)
        self.assertNotIn("if unified_age > 0.2 and not active('unified-upcoming.yml'):", WATCHDOG)

    def test_automation_watchdog_changes_do_not_trigger_a_static_pages_deploy(self):
        self.assertNotIn(
            "      - '.github/workflows/automation_watchdog.yml'",
            PAGES,
            "watchdog-only changes must not consume a Cloudflare Pages production deployment",
        )

    def test_watchdog_contract_is_run_by_research_pr_validation(self):
        self.assertIn("scripts/test_automation_watchdog_research_recovery.py", RESEARCH)
        self.assertIn("python scripts/test_automation_watchdog_research_recovery.py", RESEARCH)

    def test_watchdog_action_log_is_initialized_before_recovery_paths(self):
        marker = "          python - <<'PY'"
        start = WATCHDOG.index(marker) + len(marker)
        start = WATCHDOG.index(chr(10), start) + 1
        end = WATCHDOG.index("          PY", start)
        script = textwrap.dedent(WATCHDOG[start:end])
        self.assertIn("actions = []", script)
        self.assertLess(
            script.index("actions = []"),
            script.index("actions.append("),
            "Recovery paths can append diagnostics before the old monitor section; initialize the action log first.",
        )

    def test_inline_watchdog_recovery_script_is_valid_python(self):
        marker = "          python - <<'PY'"
        start = WATCHDOG.index(marker) + len(marker)
        start = WATCHDOG.index(chr(10), start) + 1
        end = WATCHDOG.index("          PY", start)
        script = textwrap.dedent(WATCHDOG[start:end])
        compile(script, "automation_watchdog_inline.py", "exec")


if __name__ == "__main__":
    unittest.main(verbosity=2)
