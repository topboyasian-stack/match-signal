#!/usr/bin/env python3
"""Prevent Pages from smoke-testing the desk before its fresh board is published."""
from __future__ import annotations

import re
import runpy
import textwrap
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGES_WORKFLOW = (ROOT / ".github/workflows/cloudflare-pages.yml").read_text(encoding="utf-8")
BOARD_WORKFLOW = (ROOT / ".github/workflows/unified-upcoming.yml").read_text(encoding="utf-8")
MONITOR_WORKFLOW = (ROOT / ".github/workflows/qualified-best-production-watch.yml").read_text(encoding="utf-8")
SCHEDULE_MONITOR_WORKFLOW = (ROOT / ".github/workflows/qualified-best-health-watch-v2.yml").read_text(encoding="utf-8")
LOGO_WORKFLOW = (ROOT / ".github/workflows/sync-club-logos.yml").read_text(encoding="utf-8")
WATCHDOG_WORKFLOW = (ROOT / ".github/workflows/automation_watchdog.yml").read_text(encoding="utf-8")
PROMOTION_WORKFLOW = (ROOT / ".github/workflows/builder-production-promotion.yml").read_text(encoding="utf-8")
BUILDER_WORKFLOW = (ROOT / ".github/workflows/odds_builder.yml").read_text(encoding="utf-8")
ENSURE_BUILDER_REFRESH = (ROOT / "scripts/ensure_odds_builder_refresh.py").read_text(encoding="utf-8")


def workflow_push_paths(source: str) -> set[str]:
    start = source.find("  push:\n")
    if start < 0:
        return set()
    paths_start = source.find("    paths:\n", start)
    if paths_start < 0:
        return set()
    # Stop at the next top-level event key, not workflow_dispatch specifically.
    # Pull-request paths must never be mistaken for direct production push paths.
    next_event = re.search(r"(?m)^  [A-Za-z_][A-Za-z0-9_-]*:\s*$", source[paths_start + len("    paths:\n"):])
    paths_end = paths_start + len("    paths:\n") + next_event.start() if next_event else len(source)
    return set(re.findall(r"^      - '([^']+)'$", source[paths_start:paths_end], re.MULTILINE))


def workflow_schedule_crons(source: str) -> list[str]:
    start = source.find("  schedule:\n")
    if start < 0:
        return []
    body_start = start + len("  schedule:\n")
    next_event = re.search(r"(?m)^  [A-Za-z_][A-Za-z0-9_-]*:", source[body_start:])
    end = body_start + next_event.start() if next_event else len(source)
    return [
        line.strip().split("'")[1]
        for line in source[start:end].splitlines()
        if "- cron: '" in line
    ]


class FreshnessDeployOrderingTests(unittest.TestCase):
    def test_nba_source_tests_do_not_bypass_ordered_basketball_promotion(self):
        match = re.search(r"allowed='([^']+)'", PAGES_WORKFLOW)
        self.assertIsNotNone(match, "Pages direct-promotion guard must expose its explicit allowlist")
        self.assertIn(
            "|.github/workflows/nba-source-tests.yml|",
            match.group(1),
            "NBA source tests may accompany a separately allowlisted safe static update",
        )
        paths = workflow_push_paths(PAGES_WORKFLOW)
        self.assertNotIn("basketball-live.js", paths)
        self.assertNotIn("basketball.html", paths)
        self.assertNotIn("|basketball-live.js|", match.group(1))
        self.assertNotIn("|basketball.html|", match.group(1))

    def test_single_selection_gate_regression_files_are_allowed_with_safe_ui_promotion(self):
        match = re.search(r"allowed='([^']+)'", PAGES_WORKFLOW)
        self.assertIsNotNone(match, "Pages direct-promotion guard must expose its explicit allowlist")
        for path in (
            ".github/workflows/single-selection-gate-regression.yml",
            "scripts/test_selection_gate_contract.py",
            "scripts/test_single_selection_gate_bridge.mjs",
        ):
            with self.subTest(path=path):
                self.assertIn("|" + path + "|", match.group(1))

    def test_live_sportybet_timestamp_fix_paths_are_allowlisted(self):
        match = re.search(r"allowed='([^']+)'", PAGES_WORKFLOW)
        self.assertIsNotNone(match, "Pages direct-promotion guard must expose its explicit allowlist")
        for path in (
            "scripts/predict_today.py",
            "scripts/test_predict_today_market_matching.py",
        ):
            with self.subTest(path=path):
                self.assertIn("|" + path + "|", match.group(1))

    def test_virtual_qualified_rows_wait_for_the_next_60_minute_window(self):
        upcoming = runpy.run_path(str(ROOT / "scripts" / "unified_upcoming.py"))
        gate = upcoming["apply_virtual_kickoff_window_gate"]
        now = datetime(2026, 10, 14, 22, 0, tzinfo=timezone.utc)
        qualified = "BETTING_QUALIFIED_PAPER"
        self.assertEqual(gate(qualified, now + timedelta(hours=5), now), "KICKOFF_WINDOW_PENDING")
        self.assertEqual(gate(qualified, now + timedelta(minutes=61), now), "KICKOFF_WINDOW_PENDING")
        self.assertEqual(gate(qualified, now + timedelta(minutes=60), now), qualified)
        self.assertEqual(gate(qualified, now + timedelta(minutes=1), now), qualified)
        self.assertEqual(gate(qualified, now, now), "KICKOFF_WINDOW_PENDING")
        self.assertEqual(gate(qualified, now - timedelta(seconds=1), now), "KICKOFF_WINDOW_PENDING")
        # Existing model/value blockers must remain the reported blocker.
        self.assertEqual(gate("EDGE_BELOW_2PCT", now + timedelta(hours=5), now), "EDGE_BELOW_2PCT")

    def test_logo_registry_refreshes_after_live_team_feeds(self):
        events_end = LOGO_WORKFLOW.find("\npermissions:")
        self.assertGreater(events_end, 0)
        events = LOGO_WORKFLOW[:events_end]
        self.assertIn('      - "Match Signal Odds Builder"', events)
        self.assertIn('      - "Match Signal Virtual Lab Live Sync"', events)
        self.assertIn("    types: [completed]", events)
        self.assertIn("github.event.workflow_run.conclusion == 'success'", LOGO_WORKFLOW)

    def test_board_schedule_is_offset_from_hour_boundary(self):
        crons = workflow_schedule_crons(BOARD_WORKFLOW)
        self.assertIn("5-59/5 * * * *", crons)
        self.assertNotIn("2-59/5 * * * *", crons, "cron must change to re-arm the missing scheduled board publisher")
        self.assertNotIn("*/5 * * * *", crons)
        self.assertNotIn("*/5 * * * *", crons)

    def test_builder_promotion_refresh_isolated_from_normal_board_queue(self):
        # GitHub replaces older pending runs within one concurrency group. The Builder's
        # pre/post refresh must therefore use a dedicated group and exact dispatch filtering.
        self.assertIn(
            "group: match-signal-unified-upcoming-v14-${{ github.event_name }}-",
            BOARD_WORKFLOW,
            "push/schedule/dispatch/upstream events must not compete for one pending board slot",
        )
        self.assertIn("github.event.workflow_run.name", BOARD_WORKFLOW)
        self.assertIn("inputs.promotion_child", BOARD_WORKFLOW)
        self.assertIn("cancel-in-progress: false", BOARD_WORKFLOW)
        self.assertIn('dispatch_url="$(gh workflow run unified-upcoming.yml --ref main -f promotion_child=true)"', PROMOTION_WORKFLOW)
        self.assertIn('board_run_id="$(dispatch_validated_board_run)"', PROMOTION_WORKFLOW)
        self.assertIn('board_dispatch_url="$(gh workflow run unified-upcoming.yml --ref main -f promotion_child=true)"', PROMOTION_WORKFLOW)
        self.assertIn('board_run_id="${board_dispatch_url##*/}"', PROMOTION_WORKFLOW)
        self.assertIn('deploy_dispatch_url="$(gh workflow run cloudflare-pages.yml --ref main -f source=ordered-promotion)"', PROMOTION_WORKFLOW)
        self.assertIn('deploy_run_id="${deploy_dispatch_url##*/}"', PROMOTION_WORKFLOW)
        self.assertIn('board_run_id="$(dispatch_validated_post_build_board)"', PROMOTION_WORKFLOW)
        self.assertIn('deploy_run_id="$(dispatch_validated_pages)"', PROMOTION_WORKFLOW)
        self.assertIn("for source_attempt in $(seq 1 4); do", PROMOTION_WORKFLOW)
        self.assertEqual(PROMOTION_WORKFLOW.count("for dispatch_attempt in $(seq 1 4); do"), 2)
        self.assertEqual(PROMOTION_WORKFLOW.count("get_workflow_run_field() {"), 3)
        self.assertIn("jq -r --arg field \"$field\" '.[$field] // empty'", PROMOTION_WORKFLOW)
        self.assertIn("Timed out waiting for GitHub Actions run record $run_id to appear.", PROMOTION_WORKFLOW)
        self.assertEqual(
            PROMOTION_WORKFLOW.count("select(.event =="),
            2,
            "only the two Builder waits should scan workflow runs; direct dispatches must be polled by exact run ID",
        )

        self.assertNotIn(
            '"scripts/test_deploy_freshness_order.py"',
            PROMOTION_WORKFLOW,
            "test-only edits must not enqueue production promotions or replace pending runs",
        )

    def test_monitor_schedule_is_rearmed_and_deployment_trigger_is_preserved(self):
        # Keep deployment-triggered monitoring separate from the newly registered cron identity.
        self.assertEqual(workflow_schedule_crons(MONITOR_WORKFLOW), [])
        crons = workflow_schedule_crons(SCHEDULE_MONITOR_WORKFLOW)
        self.assertIn("2,12,22,32,42,52 * * * *", crons)
        self.assertNotIn("6,16,26,36,46,56 * * * *", crons, "schedule must move to a fresh workflow identity")
        self.assertNotIn("*/5 * * * *", crons)
        events_end = MONITOR_WORKFLOW.find("\npermissions:")
        self.assertGreater(events_end, 0)
        events = MONITOR_WORKFLOW[:events_end]
        self.assertIn('      - "Deploy Match Signal to Cloudflare Pages"', events)
        self.assertIn("    types: [completed]", events)
        self.assertIn("QUALIFIED_BEST_MONITOR_WORKFLOW_FILE: qualified-best-health-watch-v2.yml", MONITOR_WORKFLOW)
        self.assertIn("QUALIFIED_BEST_MONITOR_WORKFLOW_FILE: qualified-best-health-watch-v2.yml", SCHEDULE_MONITOR_WORKFLOW)

    def test_watchdog_schedule_is_rearmed_and_stale_board_self_heals_quickly(self):
        crons = workflow_schedule_crons(WATCHDOG_WORKFLOW)
        self.assertIn("3,13,23,33,43,53 * * * *", crons)
        self.assertNotIn("8,18,28,38,48,58 * * * *", crons, "cron must change to re-arm the missing scheduled watchdog")
        self.assertIn("UNIFIED_UPCOMING_MAX_AGE_MINUTES = 15", WATCHDOG_WORKFLOW)
        self.assertIn("UNIFIED_UPCOMING_DISPATCH_COOLDOWN_MINUTES = 10", WATCHDOG_WORKFLOW)
        self.assertIn("UNIFIED_UPCOMING_STALE_RUN_MAX_AGE_MINUTES = 40", WATCHDOG_WORKFLOW)
        self.assertIn("unified_upcoming_refresh_status", WATCHDOG_WORKFLOW)
        self.assertNotIn("if unified_age > 0.2 and not active('unified-upcoming.yml'):", WATCHDOG_WORKFLOW)
        self.assertIn("'unified_upcoming_hours': 0.2", WATCHDOG_WORKFLOW)

    def test_watchdog_has_event_driven_monitoring_and_bounded_failure_recovery(self):
        self.assertIn('"Match Signal Unified Upcoming Board"', WATCHDOG_WORKFLOW)
        self.assertIn('"Deploy Match Signal to Cloudflare Pages"', WATCHDOG_WORKFLOW)
        self.assertIn('"Match Signal Odds Ticket Tracker"', WATCHDOG_WORKFLOW)
        self.assertIn('"Match Signal Odds Builder"', WATCHDOG_WORKFLOW)
        self.assertIn('"Match Signal NBA In-Game Behavior Recorder"', WATCHDOG_WORKFLOW)
        self.assertIn("github.event.workflow_run.conclusion != 'success'", WATCHDOG_WORKFLOW, "successful board completions should be checked after deployment, not before it")
        self.assertIn("if: github.event_name != 'workflow_run'\n        run: python -m pip install --upgrade requests", WATCHDOG_WORKFLOW, "event-driven health checks must not reinstall the feed-sync dependency")
        self.assertIn("if: github.event_name != 'workflow_run'", WATCHDOG_WORKFLOW)
        self.assertIn("WATCHDOG_SOURCE_WORKFLOW_CONCLUSION", WATCHDOG_WORKFLOW)
        self.assertIn("source_workflow_conclusion != 'success'", WATCHDOG_WORKFLOW)
        self.assertIn("retry_age < 20", WATCHDOG_WORKFLOW)
        self.assertIn("qualified_best_monitor_last_run_age_minutes", WATCHDOG_WORKFLOW)
        self.assertIn("qualified_best_monitor_last_scheduled_run_age_minutes", WATCHDOG_WORKFLOW)
        self.assertIn("qualified_best_monitor_last_fallback_dispatch_age_minutes", WATCHDOG_WORKFLOW)
        self.assertIn("workflow', 'run', 'qualified-best-health-watch-v2.yml'", WATCHDOG_WORKFLOW)
        self.assertIn("monitor_schedule_fallback_needed = monitor_schedule_status in {'STALE', 'MISSING_SCHEDULED_RUN'}", WATCHDOG_WORKFLOW)
        self.assertIn("monitor_dispatch_age_minutes < 10", WATCHDOG_WORKFLOW, "a stale/missing schedule should auto-repair even when a recent deployment-triggered check exists, but fallback dispatches need a cooldown")
        self.assertIn("elif active('qualified-best-production-watch.yml') and not monitor_schedule_fallback_needed:", WATCHDOG_WORKFLOW, "an active deploy-triggered monitor must not suppress fallback when cron is stale or missing")
        self.assertIn("A deployment-triggered monitor is active; the fallback is queued behind it.", WATCHDOG_WORKFLOW, "record that the fallback is queued behind the active deployment check")
        self.assertIn("or (watchdog_event_name == 'workflow_run' and source_workflow_conclusion == 'success')", WATCHDOG_WORKFLOW)
        self.assertIn("watchdog_event_name == 'workflow_run' and source_workflow_conclusion == 'success'", WATCHDOG_WORKFLOW)
        self.assertIn('      - "Match Signal Virtual Lab Live Sync"', WATCHDOG_WORKFLOW)
        self.assertIn("and source_workflow_conclusion == 'success'", WATCHDOG_WORKFLOW, "the event-driven browser fallback must run only after Cloudflare deployment succeeds")
        self.assertIn("MISSING_SCHEDULED_RUN", WATCHDOG_WORKFLOW, "flag when a newly registered monitor workflow still has no scheduled invocation after its 15-minute startup grace")
        self.assertIn("actions/workflows/qualified-best-health-watch-v2.yml", WATCHDOG_WORKFLOW, "derive the startup grace from the workflow registration date")
        step_start = WATCHDOG_WORKFLOW.index("      - name: Check freshness and self-heal stale workflows")
        heredoc_start = WATCHDOG_WORKFLOW.index("          python - <<'PY'\n", step_start) + len("          python - <<'PY'\n")
        heredoc_end = WATCHDOG_WORKFLOW.index("\n          PY", heredoc_start)
        embedded_python = textwrap.dedent(WATCHDOG_WORKFLOW[heredoc_start:heredoc_end])
        compile(embedded_python, ".github/workflows/automation_watchdog.yml:embedded-check", "exec")

    def test_watchdog_continues_self_heal_when_virtual_feed_fails(self):
        sync_step = re.search(
            r"(?ms)^      - name: Refresh Virtual Lab live snapshot\n(.*?)(?=^      - name: )",
            WATCHDOG_WORKFLOW,
        )
        self.assertIsNotNone(sync_step, "Watchdog must have a dedicated Virtual Lab sync step")
        self.assertIn(
            "if python scripts/virtual_lab_sync.py; then",
            sync_step.group(0),
            "Virtual Lab upstream outage must not abort the watchdog before stale-board recovery",
        )
        self.assertIn(
            "Continuing into freshness checks and stale-board recovery.",
            sync_step.group(0),
        )

    def test_cloudflare_deploy_concurrency_is_scoped_after_eligible_event_filter(self):
        before_jobs = PAGES_WORKFLOW.split("\njobs:", 1)[0]
        deploy_job = PAGES_WORKFLOW.split("\n  deploy:", 1)[1]
        self.assertNotIn("\nconcurrency:", before_jobs, "workflow-level locking lets an ineligible skipped workflow_run replace a pending deployment")
        self.assertIn("github.event.workflow_run.conclusion == 'success'", deploy_job)
        self.assertIn("    concurrency:\n      group: cloudflare-pages-v3\n      cancel-in-progress: false", deploy_job, "only an eligible deploy job should enter the shared production promotion queue")
        nba_probe = re.search(r"(?ms)^      - name: Verify NBA manual ticket gate on production and immutable artifact\n(.*?)(?=^      - name: )", PAGES_WORKFLOW)
        self.assertIsNotNone(nba_probe, "production deployment must probe the independent NBA release gate")
        self.assertIn("id: nba-production-gate", nba_probe.group(0))
        self.assertIn("if: always()", nba_probe.group(0),
                      "the NBA gate probe must still run when unrelated page smoke checks fail")
        recorder = re.search(r"(?ms)^      - name: Record Cloudflare production verification\n(.*?)(?=^      - name: |\Z)", PAGES_WORKFLOW)
        self.assertIsNotNone(recorder)
        self.assertIn("if: always()", recorder.group(0),
                      "persist production gate evidence even when a separate smoke check fails")

    def test_pages_deploy_is_promotion_driven_with_guarded_cache_only_promotion(self):
        events_end = PAGES_WORKFLOW.find("\npermissions:")
        self.assertGreater(events_end, 0)
        events = PAGES_WORKFLOW[:events_end]
        self.assertNotIn('      - "Match Signal Unified Upcoming Board"', events,
                         "Pages must not deploy on initial board completion before the matching Builder artifact exists")
        self.assertNotIn('      - "Match Signal Persistent Club Logo Registry"', events,
                         "a logo workflow_run can race the ordered Builder promotion and deploy a stale Builder artifact; registry commits already deploy through scoped push paths")
        self.assertNotIn("  workflow_run:", events,
                         "production deployment must be triggered by scoped static pushes or the ordered Builder Production Promotion dispatch, not unrelated completed workflows")
        self.assertIn("  workflow_dispatch:", events)
        self.assertIn("source:", events)
        self.assertIn("default: none", events)
        self.assertIn("inputs.source == 'ordered-promotion'", PAGES_WORKFLOW,
                      "a direct Pages workflow_dispatch must require the ordered-promotion source token")
        self.assertIn("source=ordered-promotion", PROMOTION_WORKFLOW,
                      "only the ordered Builder Production Promotion may authorize a Pages workflow_dispatch")

        # Direct promotion is limited to UI/static assets and scoped APIs that do not depend on fresh board/Builder data.
        # The shared ticket handler and its contract-test workflow must not bypass ordered promotion or trigger a Pages deploy by themselves.
        direct_paths = workflow_push_paths(PAGES_WORKFLOW)
        self.assertNotIn(".github/workflows/efootball-market-research-tests.yml", direct_paths,
                         "CI-only test workflow changes must not trigger a production Pages deployment")
        self.assertNotIn("functions/api/sportybet-booking.js", direct_paths,
                         "the shared ticket handler must use ordered board/Builder promotion")
        self.assertNotIn("basketball.html", direct_paths,
                         "Basketball page changes must use ordered board/Builder promotion")
        self.assertNotIn("basketball-live.js", direct_paths,
                         "Basketball live-feed UI changes must use ordered board/Builder promotion")
        self.assertNotIn("functions/api/sportybet-basketball.js", direct_paths,
                         "the NBA live feed must use ordered promotion with fresh board/Builder evidence")
        self.assertNotIn("functions/api/sportybet-basketball-booking.js", direct_paths,
                         "the Basketball ticket gate must use ordered promotion")
        self.assertIn('      - "basketball.html"', PROMOTION_WORKFLOW)
        self.assertIn('      - "basketball-live.js"', PROMOTION_WORKFLOW)
        self.assertIn('      - "functions/api/sportybet-basketball.js"', PROMOTION_WORKFLOW)
        self.assertIn('      - "functions/api/sportybet-basketball-booking.js"', PROMOTION_WORKFLOW)
        self.assertNotIn("scripts/test_ticket_drawer_contract.py", direct_paths,
                         "contract-test edits must not deploy Pages without production-code changes")
        self.assertNotIn(".github/workflows/ticket-drawer-contract.yml", direct_paths,
                         "test-workflow edits must not deploy Pages by themselves")
        self.assertNotIn("scripts/test_nba_production_gate.mjs", direct_paths,
                         "production-gate test edits must not trigger a deployment by themselves")
        self.assertNotIn("scripts/test_deploy_freshness_order.py", workflow_push_paths(BOARD_WORKFLOW),
                         "deployment-order test edits must not trigger an unrelated board rebuild")
        self.assertIn("node scripts/test_nba_production_gate.mjs", PAGES_WORKFLOW,
                      "the NBA gate probe must remain part of every Pages deployment")
        self.assertIn('      - "functions/api/sportybet-booking.js"', PROMOTION_WORKFLOW,
                      "shared ticket-handler changes must still reach production through ordered promotion")
        self.assertIn("data/club-logo-registry.json", direct_paths)
        self.assertIn("assets/club-logos/**", direct_paths)
        expected_direct_paths = {
            "_headers",
            "index.html",
            "monitored-leagues.html",
            "league.html",
            "upcoming.html",
            "qualified-best.html",
            "qualified-best-design.css",
            "sport-hubs-design.css",
            "independent-sport-design.css",
            "darts.html",
            "table-tennis.html",
            "odds-builder.html",
            "expansion-odds-builder.js",
            "functions/api/odds-builder-data.js",
            "functions/api/analyst/market-evidence.js",
            "functions/api/analyst/chat.js",
            "functions/api/analyst/parse-ticket.js",
            "functions/api/analyst/records.js",
            "functions/_shared/analyst.mjs",
            "analyst.html",
            "analyst.js",
            "workspace-ui.css",
            "functions/api/public/market-alternatives.js",
            "functions/api/sportybet-virtual-results.js",
            "functions/api/espn.js",
            "functions/api/ball-tracking.js",
            "scripts/test_sportmonks_live_discovery.mjs",
            ".github/workflows/sportmonks-live-feed-monitor.yml",
            "match-signal-theme.css",
            "match-tracker.html",
            "match-tracker-v2.html",
            "match-tracker-v2.js",
            "match-tracker-v3.html",
            "odds-builder-design.css",
            "reports.html",
            "reports-design.css",
            "virtual-lab/index.html",
            "virtual-lab-terminal.css",
            "football.html",
            "tennis.html",
            "live.html",
            "match-signal-ip.js",
            "api-access.html",
            "basketball-design.css",
            "wrangler.toml",
            "sport-hubs.css",
            "sport-hubs.js",
            "qualified-alternatives.js",
            "ms-design-system.css",
            "core-workspaces-design.css",
            "league-logos.js",
            "workspace-ui.js",
            "scripts/test_workspace_terminal_design.mjs",
            "scripts/stage_nba_pages_snapshot_archive.py",
            "scripts/test_nba_pages_snapshot_archive.py",
            "data/club-logo-registry.json",
            "data/nba_totals_oos_value_test.json",
            "data/nba_totals_probability_value_experiment.json",
            "assets/club-logos/**",
            "data/licenses/**",
        }
        self.assertEqual(direct_paths, expected_direct_paths)
        builder_owned_paths = {
            "scripts/odds_builder.py",
            "scripts/odds_builder_core.py",
            "scripts/test_odds_builder_score_replay.py",
            "scripts/test_odds_builder_upcoming_desk_recent_losses.py",
            ".github/workflows/odds_builder.yml",
            "functions/api/sportybet-booking.js",
            ".github/workflows/cloudflare-pages.yml",
            "basketball.html",
            "basketball-live.js",
            "functions/api/sportybet-basketball.js",
            "functions/api/sportybet-basketball-booking.js",
            "ticket-drawer.js",
            "ticket-drawer.css",
            ".github/workflows/unified-upcoming.yml",
        }
        self.assertTrue(builder_owned_paths.isdisjoint(direct_paths),
                        "Builder data/code and shared-ticket changes must deploy only after a fresh Unified Upcoming board")
        self.assertIn('"ticket-drawer.js"', PROMOTION_WORKFLOW)
        self.assertIn('"ticket-drawer.css"', PROMOTION_WORKFLOW)
        self.assertIn('"china-u18.html"', PROMOTION_WORKFLOW)
        self.assertIn('"china-u18.js"', PROMOTION_WORKFLOW)
        self.assertIn("name: Guard cache-only direct promotion", PAGES_WORKFLOW)
        allowed_line = next(line for line in PAGES_WORKFLOW.splitlines() if "allowed='|" in line)
        self.assertNotIn("|functions/api/sportybet-booking.js|", allowed_line,
                         "the shared ticket handler is not eligible for direct promotion")
        self.assertNotIn("|basketball.html|", allowed_line)
        self.assertNotIn("|basketball-live.js|", allowed_line)
        self.assertNotIn("|functions/api/sportybet-basketball.js|", allowed_line)
        self.assertNotIn("|functions/api/sportybet-basketball-booking.js|", allowed_line)
        self.assertNotIn("|scripts/test_ticket_drawer_contract.py|", allowed_line,
                         "contract-test-only edits are not direct deployment inputs")
        self.assertNotIn("|.github/workflows/ticket-drawer-contract.yml|", allowed_line,
                         "test-workflow-only edits are not direct deployment inputs")
        self.assertNotIn("|scripts/test_nba_production_gate.mjs|", allowed_line,
                         "production-gate test-only edits are not direct deployment inputs")
        self.assertIn("if: github.event_name == 'push'", PAGES_WORKFLOW)
        self.assertIn("compare/${BEFORE_SHA}...${PUSH_SHA}", PAGES_WORKFLOW)
        self.assertIn("const forcedRevalidation=cacheControl.includes('max-age=0')&&cacheControl.includes('must-revalidate')", PAGES_WORKFLOW)
        for allowed_path in (
            *expected_direct_paths,
            "scripts/test_deploy_freshness_order.py",
            "scripts/test_workflow_trigger_boundaries.py",
            "scripts/test_prediction_desk_gates.mjs",
            "scripts/test_efootball_market_research.py",
            "scripts/test_upcoming_desk_policy.py",
            "docs/PREDICTION_DESK_POLICY.md",
            "schemas/user-ticket-review.schema.json",
            "scripts/audit_user_ticket_review.py",
            "scripts/test_user_ticket_review.py",
            "scripts/test_analyst_module.mjs",
            "scripts/test_analyst_routes.mjs",
            "scripts/test_analyst_parse_ticket.mjs",
            "scripts/test_cloudflare_only_deploy.mjs",
            "docs/AI_ANALYST_UPGRADE.md",
            ".github/workflows/ai-analyst-foundation-tests.yml",
            "scripts/qualified_best_monitor.mjs",
            "scripts/test_qualified_best_monitor.mjs",
            ".github/workflows/qualified-best-watch.yml",  # historical delete path for this schedule migration
            ".github/workflows/qualified-best-production-watch.yml",
            ".github/workflows/qualified-best-live-monitor.yml",  # historical delete path for this schedule migration
            ".github/workflows/unified-upcoming.yml",
        ):
            self.assertIn(allowed_path, PAGES_WORKFLOW)

    def test_pages_wait_for_the_exact_fresh_board_to_reach_production(self):
        self.assertIn("getFrom(deploymentBase, '/data/unified_upcoming.json')", PAGES_WORKFLOW)
        self.assertIn("immutableBoardGeneratedAt", PAGES_WORKFLOW)
        self.assertIn("attempt<=10", PAGES_WORKFLOW)
        self.assertIn("verifiedProductionBoard=snapshot", PAGES_WORKFLOW)
        self.assertIn("stale board timestamps cannot pass deployment verification", PAGES_WORKFLOW)
        self.assertIn("async function verifyImmutableContract(contract)", PAGES_WORKFLOW)
        self.assertIn("attempt <= 6", PAGES_WORKFLOW)
        self.assertIn("Immutable deployment verification exhausted retries", PAGES_WORKFLOW)

    def test_pages_inputs_route_through_board_workflow(self):
        board_paths = workflow_push_paths(BOARD_WORKFLOW)
        self.assertTrue(board_paths, "Unified workflow should trigger on publishable source/data paths")
        required_inputs = {
            "index.html",
            "upcoming.html",
            "qualified-best.html",
            "sport-hubs.js",
            "sport-hubs.css",
            "workspace-ui.js",
            "league.html",
            # Broad API changes intentionally bypass the large board publication;
            # board-owned inputs stay explicitly enumerated below.
            "data/predictions.json",
            "data/darts_*.json",
            "data/table_tennis_*.json",
            "data/pdl_predictions.json",
            "data/tennis_forward_status.json",
            "data/club-logo-registry.json",
            "assets/club-logos/**",
        }
        missing = sorted(required_inputs - board_paths)
        self.assertEqual(missing, [], f"Deployable inputs bypass the Unified board workflow: {missing}")
        self.assertNotIn("data/odds_ticket_tracker.json", board_paths,
                         "Tracker output is downstream and must not retrigger Upcoming.")

        # The live snapshot is an output of Virtual Lab Live Sync. The board
        # consumes that workflow's successful completion, so a second push-path
        # trigger would launch duplicate/cancelling board builds for the same poll.
        workflow_run_block = BOARD_WORKFLOW.split("  workflow_run:", 1)[1].split("\n  schedule:", 1)[0]
        self.assertIn('"Match Signal Virtual Lab Live Sync"', workflow_run_block)
        self.assertIn('"Match Signal Virtual Lab Collector"', workflow_run_block)
        self.assertNotIn("data/virtual_lab_live.json", board_paths)

    def test_builder_promotion_requires_real_live_alternatives_and_drawer_readiness(self):
        self.assertIn('verification_status" = "VERIFIED" ] && [ "$booking_status" = "VERIFIED"', PROMOTION_WORKFLOW)
        self.assertIn('verification_status" = "VERIFIED_WITH_DIAGNOSTIC_INCOMPLETE" ] && [ "$booking_status" = "NO_FUTURE_BATCH"', PROMOTION_WORKFLOW)
        self.assertIn('booking_state_ready" != "true"', PROMOTION_WORKFLOW)
        self.assertIn('alternatives_status" != "READY"', PROMOTION_WORKFLOW)
        self.assertIn('alternatives_count" -le 0', PROMOTION_WORKFLOW)
        self.assertIn('drawer_status" != "READY"', PROMOTION_WORKFLOW)
        self.assertIn("No qualified combined batch exists; booking/code issuance remains unavailable", PROMOTION_WORKFLOW)
        self.assertIn("Fresh Cloudflare deployment did not meet alternative/drawer release readiness", PROMOTION_WORKFLOW)

    def test_builder_promotion_waits_for_each_board_triggered_builder_before_pages(self):
        self.assertIn("uses: actions/checkout@v4", PROMOTION_WORKFLOW)
        self.assertRegex(PROMOTION_WORKFLOW, r"group: builder-production-promotion-v\d+")
        self.assertIn("timeout-minutes: 60", PROMOTION_WORKFLOW)
        self.assertIn("Refresh Unified Upcoming before rebuilding the Builder", PROMOTION_WORKFLOW)
        self.assertEqual(PROMOTION_WORKFLOW.count("gh workflow run unified-upcoming.yml --ref main -f promotion_child=true"), 2)
        self.assertIn("promotion_child:", BOARD_WORKFLOW)
        self.assertIn("SKIP_PROMOTION: ${{ github.event_name == 'workflow_dispatch' && inputs.promotion_child == true }}", BOARD_WORKFLOW)
        self.assertIn("Wait for Builder refresh triggered by the pre-build board", PROMOTION_WORKFLOW)
        self.assertIn("Publish the rebuilt Builder through Unified Upcoming", PROMOTION_WORKFLOW)
        self.assertIn("Wait for Builder refresh triggered by the post-build board", PROMOTION_WORKFLOW)
        self.assertIn('board_published_at="$(', PROMOTION_WORKFLOW)
        self.assertIn("BOARD_PUBLISHED_AT: ${{ steps.pre-build-board.outputs.board_published_at }}", PROMOTION_WORKFLOW)
        self.assertIn("BOARD_PUBLISHED_AT: ${{ steps.post-build-board.outputs.board_published_at }}", PROMOTION_WORKFLOW)
        self.assertEqual(len(re.findall(r"\.created_at >= .*BOARD_PUBLISHED_AT", PROMOTION_WORKFLOW)), 2)
        self.assertNotIn("compare/$BOARD_PUBLISHED_SHA...$candidate_sha", PROMOTION_WORKFLOW,
                         "Builder event SHAs can lag concurrent main commits; wait by publication time instead.")
        self.assertIn("BOARD_DISPATCHED_AT: ${{ steps.post-build-board.outputs.dispatched_at }}", PROMOTION_WORKFLOW)
        self.assertIn("BOARD_PUBLISHED_AT: ${{ steps.post-build-board.outputs.board_published_at }}", PROMOTION_WORKFLOW)
        self.assertIn('Path("data/unified_upcoming.json")', PROMOTION_WORKFLOW)
        self.assertIn('Path("data/prediction_desk_health.json")', PROMOTION_WORKFLOW)
        self.assertIn('Path("data/odds_builder.json")', PROMOTION_WORKFLOW)
        self.assertIn("if not board_stamp or board_stamp < dispatched or not health_stamp or health_stamp < dispatched:", PROMOTION_WORKFLOW)
        self.assertIn("if not builder_stamp or builder_stamp < board_stamp or builder_stamp < board_published:", PROMOTION_WORKFLOW)
        self.assertIn("Main is not descended from the post-build board publication; validating current-main board/health/Builder artifacts.", PROMOTION_WORKFLOW)
        self.assertIn("Refusing Pages deployment because current-main board/health artifacts are stale.", PROMOTION_WORKFLOW)
        self.assertIn("Dispatch Cloudflare Pages after post-build board and Builder publication", PROMOTION_WORKFLOW)
        self.assertIn("gh workflow run unified-upcoming.yml --ref main -f promotion_child=true", PROMOTION_WORKFLOW)
        self.assertNotIn("gh workflow run odds_builder.yml", PROMOTION_WORKFLOW)
        self.assertIn("builder_dispatch_command(skip_promotion=skip_promotion)", ENSURE_BUILDER_REFRESH)
        self.assertIn("apply_promotion_child_handoff(decision, skip_promotion)", ENSURE_BUILDER_REFRESH)
        self.assertIn('"promotion_child_requires_builder_handoff"', ENSURE_BUILDER_REFRESH)
        self.assertIn('"skip_promotion=true"', ENSURE_BUILDER_REFRESH)
        self.assertIn("gh workflow run cloudflare-pages.yml --ref main", PROMOTION_WORKFLOW)
        self.assertIn("DEPLOY-VERIFY-CLOUDFLARE.json?ref=main", PROMOTION_WORKFLOW)
        self.assertIn("Immutable deployment /data/odds_builder.json HTTP", PAGES_WORKFLOW)
        self.assertIn("Cloudflare production hostname did not publish the exact checked-out Odds Builder artifact", PAGES_WORKFLOW)
        self.assertIn("Odds Builder artifact predates the checked-out Unified Upcoming board", PAGES_WORKFLOW)
        self.assertIn("Immutable deployment Upcoming board does not match the checked-out board artifact", PAGES_WORKFLOW)
        self.assertIn("skip_promotion:", BUILDER_WORKFLOW)
        self.assertIn("inputs.skip_promotion != true", BUILDER_WORKFLOW)
        pre_board = PROMOTION_WORKFLOW.index("Refresh Unified Upcoming before rebuilding the Builder")
        pre_builder = PROMOTION_WORKFLOW.index("Wait for Builder refresh triggered by the pre-build board")
        post_board = PROMOTION_WORKFLOW.index("Publish the rebuilt Builder through Unified Upcoming")
        post_builder = PROMOTION_WORKFLOW.index("Wait for Builder refresh triggered by the post-build board")
        pages = PROMOTION_WORKFLOW.index("Dispatch Cloudflare Pages after post-build board and Builder publication")
        self.assertLess(pre_board, pre_builder)
        self.assertLess(pre_builder, post_board)
        self.assertLess(post_board, post_builder)
        self.assertLess(post_builder, pages)
        self.assertNotIn("GH_TOKEN: " + chr(92) + chr(36) + "{{ github.token }}", PROMOTION_WORKFLOW)

    def test_builder_explicitly_dispatches_promotion_after_artifact_publish(self):
        publish_step = BUILDER_WORKFLOW.find("      - name: Commit generated accumulator artifact")
        dispatch_step = BUILDER_WORKFLOW.find("      - name: Dispatch production promotion after Builder artifact publish")
        self.assertGreaterEqual(publish_step, 0, "Builder must commit its generated artifact before promotion")
        self.assertGreater(dispatch_step, publish_step, "promotion must happen after the artifact publication step")
        self.assertIn("GH_TOKEN: ${{ github.token }}", BUILDER_WORKFLOW[dispatch_step:])
        self.assertIn("gh workflow run builder-production-promotion.yml --ref main", BUILDER_WORKFLOW[dispatch_step:])
        self.assertIn("  workflow_dispatch:", PROMOTION_WORKFLOW)
        self.assertRegex(PROMOTION_WORKFLOW, r"group: builder-production-promotion-v\d+")
        self.assertIn("cancel-in-progress: false", PROMOTION_WORKFLOW)
        self.assertIn("skip_promotion:", BUILDER_WORKFLOW)
        self.assertIn("inputs.skip_promotion != true", BUILDER_WORKFLOW)

    def test_feeder_workflows_cannot_bypass_the_board_refresh(self):
        bypasses = []
        workflow_dir = ROOT / ".github/workflows"
        for workflow_path in sorted(workflow_dir.glob("*.yml")):
            if workflow_path.name == "cloudflare-pages.yml":
                continue
            source = workflow_path.read_text(encoding="utf-8")
            if workflow_path.name in {"cloudflare-pages.yml", "builder-production-promotion.yml"}:
                continue
            if "gh workflow run cloudflare-pages.yml --ref main" in source:
                bypasses.append(str(workflow_path.relative_to(ROOT)))
        self.assertEqual(
            bypasses,
            [],
            "Feeder workflows must hand off through Unified Upcoming; only Builder promotion may dispatch Pages after a manual board refresh.",
        )
        self.assertIn("Dispatch Cloudflare Pages after post-build board and Builder publication", PROMOTION_WORKFLOW)
    def test_builder_artifact_uses_promotion_instead_of_a_duplicate_board_push_trigger(self):
        # Builder publishes data/odds_builder.json and then dispatches the promotion
        # workflow, which refreshes Unified Upcoming and waits for the board-triggered Builder run. A direct push trigger here
        # creates a second board run and a competing Pages deployment for the same artifact.
        paths = workflow_push_paths(BOARD_WORKFLOW)
        self.assertNotIn("data/odds_builder.json", paths)
        self.assertIn("gh workflow run builder-production-promotion.yml --ref main", BUILDER_WORKFLOW)
        self.assertIn("gh workflow run unified-upcoming.yml --ref main", PROMOTION_WORKFLOW)
    def test_board_owned_outputs_do_not_trigger_a_self_refresh_loop(self):
        paths = workflow_push_paths(BOARD_WORKFLOW)
        for output in (
            "data/unified_upcoming.json",
            "data/prediction_desk_health.json",
            "data/selection_candidates.json",
            "data/system_health.json",
            "data/virtual_lab_model_eval.json",
        ):
            self.assertNotIn(output, paths, f"{output} is generated by this workflow and must not retrigger it")

    def test_virtual_lab_collector_is_the_single_model_evaluation_writer(self):
        collector = (ROOT / ".github/workflows/virtual-lab-collector.yml").read_text(encoding="utf-8")
        self.assertIn("python scripts/virtual_lab_model_eval.py", collector)
        self.assertIn("data/virtual_lab_model_eval.json", collector)
        self.assertNotIn("python scripts/virtual_lab_model_eval.py", BOARD_WORKFLOW,
                         "the five-minute board refresh must not rerun the expensive chronological evaluator")
        self.assertNotIn("data/virtual_lab_model_eval.json", BOARD_WORKFLOW,
                         "the board must not stage or publish the collector-owned evaluation artifact")
        self.assertIn("Reconcile with latest main before every push.", collector)
        self.assertIn("timeout --signal=TERM --kill-after=10s 45s env GIT_TERMINAL_PROMPT=0 git fetch origin main", collector)
        self.assertIn("timeout --signal=TERM --kill-after=10s 90s env GIT_TERMINAL_PROMPT=0 git -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=30 push origin HEAD:main", collector)
        self.assertIn("Only regenerate the expensive research snapshot for a true same-file", collector)
        self.assertLess(collector.index("git fetch origin main"), collector.index("git -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=30 push origin HEAD:main"))

    def test_root_build_and_css_markers_are_generated_per_deployment(self):
        # Root-page smoke checks must follow the deployed source, not freeze the
        # 2026-10-13 pilot marker and thereby block later production changes.
        self.assertIn("id: prepare-pages", PAGES_WORKFLOW)
        self.assertIn('build_id="MS-UNIFIED-${build_tag}"', PAGES_WORKFLOW)
        self.assertIn("SOURCE_SHA: ${{ steps.source.outputs.sha }}", PAGES_WORKFLOW)
        self.assertIn('build_tag="$(date -u +%Y%m%d)-${SOURCE_SHA:0:12}"', PAGES_WORKFLOW)
        self.assertNotIn('build_tag="$(date -u +%Y%m%d)-${GITHUB_SHA:0:12}"', PAGES_WORKFLOW)
        self.assertIn('echo "build_id=$build_id" >> "$GITHUB_OUTPUT"', PAGES_WORKFLOW)
        self.assertIn("PAGES_BUILD_ID: ${{ steps.prepare-pages.outputs.build_id }}", PAGES_WORKFLOW)
        self.assertIn("const rootBuildMarker = String(process.env.PAGES_BUILD_ID || '')", PAGES_WORKFLOW)
        self.assertIn("markers:[rootBuildMarker,rootCssHref,'MS-DESK-2026.10.14-V1'", PAGES_WORKFLOW)
        self.assertIn("for (const marker of [rootBuildMarker,rootCssHref])", PAGES_WORKFLOW)
        self.assertNotIn("MS-UNIFIED-2026.10.13.4-DESIGN-PILOT1", PAGES_WORKFLOW)
        self.assertNotIn("ms-design-system.css?v=20261013-premium-terminal1", PAGES_WORKFLOW)

    def test_production_verification_json_uses_a_real_newline(self):
        # A literal backslash-n after the JSON document makes JSON.parse fail.
        self.assertIn("},indent=2)+'\\n')", PAGES_WORKFLOW)
        self.assertNotIn("},indent=2)+'\\\\n')", PAGES_WORKFLOW)
    def test_production_verification_does_not_claim_unrun_booking_smoke_passed(self):
        # A completed feed scan does not prove the booking POST was exercised.
        # NO_FUTURE_BATCH is an honest diagnostic, not a successful booking check.
        self.assertIn("booking_verified = booking.get('ok') is True and booking_status in {'PASS', 'VOLATILE_MARKET'}", PAGES_WORKFLOW)
        self.assertIn("'booking_api_post_not_verified'", PAGES_WORKFLOW)
        self.assertIn("'status':'VERIFIED' if verification_complete else 'VERIFIED_WITH_DIAGNOSTIC_INCOMPLETE'", PAGES_WORKFLOW)
        self.assertIn("'booking_api_status':'VERIFIED' if booking_verified else booking_status", PAGES_WORKFLOW)

    def test_publishing_refresh_is_not_cancelled_or_dispatched_twice(self):
        self.assertIn("cancel-in-progress: false", BOARD_WORKFLOW, "scheduled board refreshes must be allowed to publish before the next run")
        self.assertIn("group: match-signal-unified-board-publisher-v14-${{ github.event_name == 'workflow_run' && (github.event.workflow_run.name == 'Match Signal Virtual Lab Collector' || github.event.workflow_run.name == 'Match Signal Virtual Lab Live Sync') && 'source-recovery' || github.event_name == 'workflow_dispatch' && inputs.promotion_child == true && 'promotion' || 'normal' }}", BOARD_WORKFLOW)
        self.assertIn(
            "    concurrency:\n      group: match-signal-unified-board-publisher-v14-${{ github.event_name == 'workflow_run' && (github.event.workflow_run.name == 'Match Signal Virtual Lab Collector' || github.event.workflow_run.name == 'Match Signal Virtual Lab Live Sync') && 'source-recovery' || github.event_name == 'workflow_dispatch' && inputs.promotion_child == true && 'promotion' || 'normal' }}\n      cancel-in-progress: false",
            BOARD_WORKFLOW,
        )
        self.assertNotIn("gh workflow run cloudflare-pages.yml", BOARD_WORKFLOW)
        self.assertIn(
            "the refreshed Builder will hand off to the ordered production-promotion workflow.",
            BOARD_WORKFLOW,
        )
        self.assertNotIn("gh workflow run cloudflare-pages.yml", BOARD_WORKFLOW)



    def test_prediction_pipeline_leaves_selection_artifacts_to_board_publisher(self):
        source = (ROOT / ".github/workflows/tennis_pipeline.yml").read_text(encoding="utf-8")
        staged = source.split("      - name: Commit generated data and QA report", 1)[1].split("# Operational heartbeat", 1)[0]
        for path in (
            "data/selection_candidates.json",
            "data/selection_gate.json",
            "data/selection_gate_selected.json",
        ):
            with self.subTest(path=path):
                explicit_add = staged.split("git add ", 1)[1].split("\n", 1)[0]
                self.assertNotIn(path, explicit_add)
        self.assertIn(
            "git restore --source=HEAD --staged --worktree -- data/selection_candidates.json data/selection_gate.json data/selection_gate_selected.json",
            staged,
        )

    def test_prediction_pipeline_preserves_concurrently_refreshed_model_council(self):
        source = (ROOT / ".github/workflows/tennis_pipeline.yml").read_text(encoding="utf-8")
        staged = source.split("      - name: Commit generated data and QA report", 1)[1].split("# Operational heartbeat", 1)[0]
        self.assertIn(
            "git restore --source=HEAD --staged --worktree -- data/accuracy.json data/current_performance.json data/tennis_performance.json data/football_model_council.json",
            staged,
        )
        self.assertIn('git add -u data qa scripts/expansion_pipeline.py', staged)

    def test_unified_board_publish_rebases_before_bounded_pushes(self):
        source = (ROOT / ".github/workflows/unified-upcoming.yml").read_text(encoding="utf-8")
        self.assertIn("timeout --signal=TERM --kill-after=10s 45s git fetch origin main", source)
        self.assertIn("timeout --signal=TERM --kill-after=10s 90s git -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=30 push origin HEAD:main", source)
        self.assertIn("for attempt in 1 2 3 4 5 6 7 8 9 10 11 12; do", source)
        self.assertIn('sleep "$((attempt * 2))"', source)
        self.assertIn("GIT_TERMINAL_PROMPT=0", source)
        self.assertIn("after twelve synchronized attempts", source)
        self.assertIn("Newer unified board already published; skipping stale candidate.", source)
        self.assertIn("git commit --amend --no-edit", source)
        self.assertLess(source.index("git fetch origin main"), source.index("git -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=30 push origin HEAD:main"))

if __name__ == "__main__":
    unittest.main()
