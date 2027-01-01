#!/usr/bin/env python3
"""Regression checks that production artifact outputs do not re-trigger their consumers."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"


def push_paths(filename):
    """Read the on.push.paths list without requiring a YAML parser dependency."""
    lines = (WORKFLOWS / filename).read_text(encoding="utf-8").splitlines()
    in_on = False
    in_push = False
    paths = set()
    for line in lines:
        if line.strip() == "on:":
            in_on = True
            in_push = False
            continue
        if not in_on:
            continue
        if line and not line.startswith(" "):
            break
        if line.startswith("  ") and not line.startswith("    ") and line.rstrip().endswith(":"):
            in_push = line.strip() == "push:"
            continue
        if in_push and line.startswith("      - "):
            value = line.strip()[2:].strip()
            if len(value) >= 2 and value[0] in {"'", '"'} and value[-1] == value[0]:
                value = value[1:-1]
            paths.add(value)
    return paths


def main():
    builder = (WORKFLOWS / "odds_builder.yml").read_text(encoding="utf-8")
    board = (WORKFLOWS / "unified-upcoming.yml").read_text(encoding="utf-8")
    watch = (WORKFLOWS / "qualified-best-health-watch-v2.yml").read_text(encoding="utf-8")
    watchdog = (WORKFLOWS / "automation_watchdog.yml").read_text(encoding="utf-8")
    tracker = (WORKFLOWS / "odds-ticket-tracker.yml").read_text(encoding="utf-8")
    collector = (WORKFLOWS / "virtual-lab-collector.yml").read_text(encoding="utf-8")
    live_sync = (WORKFLOWS / "virtual-lab-live-sync-heartbeat.yml").read_text(encoding="utf-8")
    autopilot = (WORKFLOWS / "autopilot-refresh.yml").read_text(encoding="utf-8")
    core_pipeline = (WORKFLOWS / "tennis_pipeline.yml").read_text(encoding="utf-8")
    health_audit = (ROOT / "scripts" / "system_health_audit.py").read_text(encoding="utf-8")

    builder_paths = push_paths("odds_builder.yml")
    board_paths = push_paths("unified-upcoming.yml")
    assert "functions/**" not in board_paths, (
        "Ticket/API changes must not launch a duplicate 24MB board publication."
    )
    assert ".github/workflows/unified-upcoming.yml" not in board_paths, (
        "The board workflow must not trigger a second normal publication on its own workflow edits."
    )
    assert ".github/workflows/cloudflare-pages.yml" not in board_paths, (
        "Deployment-workflow edits must use ordered promotion rather than a parallel board run."
    )
    assert "scripts/test_live_virtual_quote_coverage.mjs" not in board_paths, (
        "Deployment smoke-test edits must not trigger an unrelated board publication."
    )
    assert ".github/workflows/qualified-best-production-watch.yml" not in board_paths, (
        "Monitor-workflow edits must not trigger an unrelated board publication."
    )
    assert "basketball.html" not in board_paths and "basketball-live.js" not in board_paths, (
        "Basketball UI changes are owned by ordered production promotion, not a parallel board publication."
    )
    tracker_paths = push_paths("odds-ticket-tracker.yml")
    collector_paths = push_paths("virtual-lab-collector.yml")
    autopilot_paths = push_paths("autopilot-refresh.yml")
    board_concurrency = board.split("\nconcurrency:\n", 1)[1].split("\njobs:\n", 1)[0]
    # Keep this suite on the collector trigger list so lock-generation repairs immediately rerun the recovery gate.
    assert "group: match-signal-unified-upcoming-v17-${{ github.event_name }}-" in board_concurrency, (
        "Bump the board queue generation to release stale runs after publisher lock changes."
    )
    assert "github.event_name" in board_concurrency, (
        "Push and upstream-completion board refreshes need separate pending queues."
    )
    assert "github.event.workflow_run.name" in board_concurrency, (
        "An unrelated upstream completion must not replace the live-prediction board refresh."
    )
    assert "inputs.promotion_child" in board_concurrency, (
        "Promotion-child discriminator must be included in the board concurrency key."
    )
    assert "format('promotion-{0}', inputs.promotion_id || 'legacy')" in board_concurrency, (
        "Each ordered Builder promotion must own a distinct workflow queue."
    )
    assert "cancel-in-progress: false" in board_concurrency, (
        "The five-minute Upcoming schedule must not cancel an active slow board build before publication."
    )
    unified_job = board.split("\n  unified:\n", 1)[1]
    assert "group: match-signal-unified-board-publisher-v17-${{ github.event_name == 'workflow_run' && (github.event.workflow_run.name == 'Match Signal Virtual Lab Collector' || github.event.workflow_run.name == 'Match Signal Virtual Lab Live Sync') && 'source-recovery' || github.event_name == 'workflow_dispatch' && inputs.promotion_child == true && format('promotion-{0}', inputs.promotion_id || 'legacy') || 'normal' }}" in unified_job and "cancel-in-progress: false" in unified_job, (
        "Normal board publications serialize together; promotion children use a separate slot, while the rebase and stale-publication guard protects concurrent publication."
    )
    assert "cancel-in-progress: false" in unified_job, (
        "A newer board trigger must queue instead of cancelling the active publisher."
    )

    # These are generated outputs, not Builder inputs. Keep the expensive Builder
    # on its 15-minute schedule and use the post-publication stale-artifact helper
    # for recovery, rather than running a full Builder on every five-minute board refresh.
    assert "data/unified_upcoming.json" not in builder_paths, (
        "Builder must rely on the Unified Upcoming workflow_run trigger, not both "
        "its artifact push and completion event."
    )
    assert "data/odds_ticket_tracker.json" not in builder_paths, (
        "Tracker output must not directly trigger the Builder; ticket calibration "
        "is refreshed on the Builder schedule and normal upstream completions."
    )
    # Builder publishes its artifact and then dispatches the promotion workflow,
    # which refreshes the board. A direct artifact push trigger would duplicate that run.
    assert "data/odds_builder.json" not in board_paths, (
        "Builder artifact must flow through the promotion workflow, not trigger a second board refresh."
    )
    assert "gh workflow run builder-production-promotion.yml --ref main" in builder

    # Ordered promotion must accept the Builder's workflow_run fallback when a
    # queued workflow_dispatch is superseded, while still requiring a successful
    # completed run before advancing to the deployment stage.
    promotion = (WORKFLOWS / "builder-production-promotion.yml").read_text(encoding="utf-8")
    escaped_quote = chr(92) + '"'
    dispatch_builder_filter = (
        f'.event == {escaped_quote}workflow_dispatch{escaped_quote} and '
        f'.head_branch == {escaped_quote}main{escaped_quote} and '
        f'.created_at >= {escaped_quote}$BOARD_PUBLISHED_AT{escaped_quote}'
    )
    automatic_builder_filter = (
        f'.event == {escaped_quote}workflow_run{escaped_quote} and '
        f'.head_branch == {escaped_quote}main{escaped_quote} and '
        f'.created_at >= {escaped_quote}$BOARD_PUBLISHED_AT{escaped_quote}'
    )
    assert promotion.count(dispatch_builder_filter) == 2, (
        "Both pre-build and post-build stages must restrict dispatch Builder candidates to the relevant published board."
    )
    assert promotion.count(automatic_builder_filter) == 2, (
        "Both pre-build and post-build stages must accept exact workflow_run Builder fallbacks after the relevant board."
    )
    assert "Ignoring superseded pre-build Builder run" in promotion
    assert "Ignoring superseded post-build Builder run" in promotion
    assert promotion.count('if [ "$builder_conclusion" = "cancelled" ] || [ "$builder_conclusion" = "skipped" ]; then') == 4, (
        "Superseded Builder runs must be retried instead of aborting the ordered promotion."
    )
    assert "Timed out waiting for a successful Builder refresh after the pre-build board." in promotion
    assert "Timed out waiting for a successful Builder refresh after the post-build board." in promotion
    post_board_wait = promotion.split("id: post-build-board", 1)[1].split("- name: Wait for Builder refresh triggered by the post-build board", 1)[0]
    assert 'if [ "$board_conclusion" = "cancelled" ] || [ "$board_conclusion" = "skipped" ]; then' in post_board_wait
    assert "dispatching a fresh child under this promotion ID" in post_board_wait
    assert promotion.count('-f promotion_id="$GITHUB_RUN_ID"') == 2
    pre_builder_wait = promotion.split("id: pre-build-builder", 1)[1].split("- name: Publish the rebuilt Builder through Unified Upcoming", 1)[0]
    post_builder_wait = promotion.split("id: post-build-builder", 1)[1].split("- name: Wait for current NBA report fingerprint before Pages dispatch", 1)[0]
    for builder_wait in (pre_builder_wait, post_builder_wait):
        assert 'if [ -z "$builder_run_id" ]; then' in builder_wait, (
            "Builder promotion must pin one eligible run while polling instead of chasing newer runs."
        )
        assert 'builder_run_id=""\n            builder_head_sha=""\n            candidates=' not in builder_wait, (
            "Do not clear the pinned Builder ID at the beginning of every polling iteration."
        )
    assert "data/odds_ticket_tracker.json" not in board_paths, (
        "Ticket tracker is downstream of the Builder; its generated output must not start another board build."
    )
    assert "data/virtual_lab_model_eval.json" not in board_paths, (
        "The model-evaluation artifact is collector-owned and must not retrigger the board workflow."
    )
    for generated_virtual_artifact in (
        "data/virtual_lab_participant_lifecycle.json",
        "data/virtual_lab_history.json",
        "data/virtual_lab_live.json",
        "data/virtual_lab_eligibility.json",
        "data/virtual_lab_participant_profiles.json",
        "data/virtual_lab_confirmed_participants.json",
        "data/virtual_lab_confirmed_participant_results.json",
        "data/virtual_lab_participants/**",
    ):
        assert generated_virtual_artifact not in board_paths, (
            f"Collector/live-sync output {generated_virtual_artifact} must be handled by its workflow_run completion, "
            "not also create a duplicate board run from push."
        )
    assert "data/virtual_lab_participants/**" not in collector_paths, (
        "The collector must not watch its own generated registry under the broad participant namespace."
    )
    assert "data/virtual_lab_participants/efootball_confirmed_watch.json" in collector_paths, (
        "The explicit manual watch input must still be able to trigger the collector."
    )
    for generated_collector_output in (
        "data/virtual_lab_confirmed_participants.json",
        "data/virtual_lab_participant_h2h.json",
        "data/virtual_lab_external_h2h.json",
        "data/virtual_lab_archive/**",
    ):
        assert generated_collector_output not in collector_paths, (
            f"Collector output {generated_collector_output} must not trigger another expensive collector run."
        )
    assert "cancel-in-progress: false" in collector, (
        "A newer trigger must wait rather than cancel settlement/evaluation; the 15-minute job timeout bounds stuck runs."
    )
    assert "timeout-minutes: 15" in collector, (
        "The collector needs a bounded job timeout aligned with its 15-minute schedule."
    )
    collector_script = (ROOT / "scripts" / "virtual_lab_collector.py").read_text(encoding="utf-8")
    for runtime_budget in (
        "RESULT_HTTP_TIMEOUT_SECONDS=8",
        "RESULT_HTTP_MAX_ATTEMPTS=2",
        "RESULT_RECENT_WINDOW_LIMIT=8",
        "RESULT_HISTORICAL_WINDOW_LIMIT=2",
        "RESULT_MAX_PAGES_PER_WINDOW=3",
        "RESULT_SETTLEMENT_BUDGET_SECONDS=240",
    ):
        assert runtime_budget in collector_script, (
            f"Collector settlement must keep its runtime bounded: missing {runtime_budget}."
        )

    model_eval_step = collector.split("      - name: Run strict chronological model evaluation", 1)[1].split("      - name:", 1)[0]
    assert "id: model_eval" in model_eval_step, model_eval_step
    assert "timeout-minutes: 5" in model_eval_step, model_eval_step
    assert "continue-on-error: true" in model_eval_step, model_eval_step
    assert "if: ${{ steps.model_eval.outcome != 'success' }}" in collector
    assert "MODEL_EVAL_OUTCOME: ${{ steps.model_eval.outcome }}" in collector
    assert "timeout --signal=TERM --kill-after=10s 300s python scripts/virtual_lab_model_eval.py" in collector, (
        "Conflict recovery must not rerun strict evaluation without a timeout."
    )

    # Unified Upcoming is the single owner of the canonical all-sports board,
    # eFootball candidate pool and shared system-health artifact. Autopilot and
    # live/settlement collectors must not publish the same files concurrently.
    assert "scripts/unified_upcoming.py" not in autopilot_paths
    assert "scripts/selection_candidate_collector.py" not in autopilot_paths
    assert "python scripts/unified_upcoming.py" not in autopilot
    assert "python scripts/selection_candidate_collector.py" not in autopilot
    autopilot_publish = autopilot.split("      - name: Publish football readiness and autopilot status", 1)[1]
    autopilot_publish = autopilot_publish.split("      - name:", 1)[0]
    assert "data/unified_upcoming.json" not in autopilot_publish
    assert "data/selection_candidates.json" not in autopilot_publish
    assert "data/system_health.json" not in autopilot_publish
    assert "git fetch origin main" in autopilot_publish
    assert autopilot_publish.index("git stash push --include-untracked") < autopilot_publish.index("git fetch origin main") < autopilot_publish.index("git rebase origin/main") < autopilot_publish.index("git push origin main"), (
        "Autopilot must stash non-owned generated health files and rebase its readiness artifacts before publishing."
    )
    assert "Readiness/source artifacts changed concurrently; rebuild on latest main." in autopilot_publish
    assert "data/predictions.json" not in autopilot_publish
    assert "data/football_prequential_validation.json" not in autopilot_publish
    assert "python scripts/model_upgrade.py" not in autopilot

    assert "cancel-in-progress: false" in autopilot, (
        "An upstream completion must not cancel an in-flight model publication."
    )

    collector_publish = collector.split("      - name: Publish collector artifacts", 1)[1]
    assert "git add " in collector_publish
    assert "git add data/system_health.json" not in collector_publish
    assert "python scripts/system_health_audit.py" not in collector_publish

    live_sync_publish = live_sync.split("      - name: Publish live snapshot without overwriting newer data", 1)[1]
    assert "git add data/virtual_lab_live.json data/system_health.json" not in live_sync_publish

    watchdog_publish = watchdog.split("      - name: Commit automation health record", 1)[1]
    assert "git add data/automation_health.json" in watchdog_publish
    assert "data/system_health.json" not in watchdog_publish
    assert "git add data/virtual_lab_live.json" not in watchdog_publish
    assert "python scripts/virtual_lab_model_eval.py" not in board, (
        "Avoid recomputing the expensive chronological evaluation on every five-minute board refresh."
    )
    assert "python scripts/virtual_lab_model_eval.py" in collector
    assert "data/virtual_lab_model_eval.json" in collector
    assert "promotion_child:" in board
    assert "cancel-in-progress: false" in board_concurrency, (
        "Ordinary scheduled refreshes must finish; promotion-child is isolated by its own concurrency group."
    )
    assert "SKIP_PROMOTION: ${{ github.event_name == 'workflow_dispatch' && inputs.promotion_child == true }}" in board

    # Verify that removing the output-to-consumer feedback does not stop updates.
    assert '"Match Signal Unified Upcoming Board"' not in builder, (
        "Avoid starting the expensive Builder after every five-minute board refresh; use its 15-minute schedule plus artifact-age recovery."
    )
    # Concurrent generated-data writers can advance main between a board
    # rebase and push. Keep a bounded but resilient retry budget with backoff.
    assert "for attempt in 1 2 3 4 5 6 7 8 9 10 11 12; do" in board
    assert 'sleep "$((attempt * 2))"' in board
    assert "after twelve synchronized attempts" in board
    assert "Ensure Odds Builder refresh follows board publication" in board, (
        "The board must retain its stale-artifact recovery step after publishing outputs."
    )
    refresh_helper = (ROOT / "scripts" / "ensure_odds_builder_refresh.py").read_text(encoding="utf-8")
    assert "BUILDER_ARTIFACT_MAX_AGE_MINUTES = 18" in refresh_helper
    assert "- cron: '*/15 * * * *'" in builder, (
        "The 15-minute Builder refresh must remain active."
    )
    assert "- cron: '5-59/5 * * * *'" in board, (
        "The five-minute Unified Upcoming refresh must remain active."
    )
    # A failed Cloudflare production pre-deploy freshness check must wake the
    # existing NBA model publisher once. Successful deploys must not create a
    # deployment -> expansion -> board -> Builder -> deployment success loop.
    live_expansion = (WORKFLOWS / "live-expansion.yml").read_text(encoding="utf-8")
    assert '"Deploy Match Signal to Cloudflare Pages"' in live_expansion
    assert "types: [completed]" in live_expansion
    assert "github.event.workflow_run.conclusion == 'failure'" in live_expansion
    assert "Test workflow recovery boundaries" in live_expansion
    assert '"Match Signal Live Prediction Pipeline"' in board
    assert '"Match Signal Virtual Lab Collector"' in board
    assert '"Match Signal Virtual Lab Live Sync"' in board

    # Tracker is still refreshed from Builder / settlement / collector outputs,
    # and its own five-minute safety schedule remains enabled.
    assert "- cron: '*/5 * * * *'" in tracker
    assert "- cron: '2,12,22,32,42,52 * * * *'" in watch
    assert "or (watchdog_event_name == 'workflow_run' and source_workflow_conclusion == 'success')" in watchdog, (
        "A successful workflow-run heartbeat must trigger the Qualified Best monitor fallback when cron delivery is stale."
    )
    assert '"Match Signal Odds Builder"' in tracker
    assert '"Match Signal Result Settlement"' in tracker
    assert '"Match Signal Virtual Lab Collector"' in tracker
    assert "data/odds_builder.json" in tracker_paths

    # Optional NBA history enrichment must not block the canonical football/tennis feed.
    nba_step = core_pipeline.split("      - name: Normalize NBA 2026 team gamelog", 1)[1].split("      - name:", 1)[0]
    assert "continue-on-error: true" in nba_step, (
        "Missing optional NBA source must not stop core football/tennis predictions."
    )
    # Keep the retired core moneyline provider distinct from the active paper-only NBA totals lane.
    assert '"basketball_core_moneyline"' in health_audit
    assert '"nba_totals_desk"' in health_audit
    assert '"basketball": {"status": "RETIRED"' not in health_audit

    print("Match Signal workflow trigger boundary tests passed.")


if __name__ == "__main__":
    main()
