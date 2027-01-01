#!/usr/bin/env python3
"""Detect and recover a stale public Upcoming board through ordered promotion. Small, independent watchdog.

The prediction engine already republishes data on main. Cloudflare Pages serves a
static snapshot, so this monitor compares the public snapshot's generated_at with
the newest board on main and starts the existing board -> Builder -> Pages
promotion only after a sustained deployment lag. It never relaxes prediction gates.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from typing import Any
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT_BOARD = "data/unified_upcoming.json"
PUBLIC_BASE = os.environ.get("MATCH_SIGNAL_PUBLIC_BASE", "https://match-signal.pages.dev").rstrip("/")
STALE_AFTER_MINUTES = 12.0
PROMOTION_COOLDOWN_MINUTES = 14.0
ACTIVE_STATES = {"queued", "in_progress", "waiting", "pending"}
WORKFLOWS = ("builder-production-promotion.yml", "cloudflare-pages.yml")


def parse_timestamp(value: Any) -> datetime:
    if not value:
        raise ValueError("missing generated_at timestamp")
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def board_counts(payload: dict[str, Any]) -> dict[str, int]:
    events = payload.get("events")
    if not isinstance(events, list):
        events = []
    counts = {"total": len(events), "efootball": 0, "virtual": 0}
    for row in events:
        if not isinstance(row, dict):
            continue
        product = str(row.get("product") or "").lower()
        sport = str(row.get("sport") or "").lower()
        if product in {"efootball_gt", "efootball_adriatic"} or sport == "efootball":
            counts["efootball"] += 1
        if sport == "virtual":
            counts["virtual"] += 1
    return counts


def freshness_decision(
    lag_minutes: float,
    *,
    active_run: bool = False,
    latest_activity_age_minutes: float | None = None,
    stale_after_minutes: float = STALE_AFTER_MINUTES,
    cooldown_minutes: float = PROMOTION_COOLDOWN_MINUTES,
) -> str:
    """Pure decision function used by the scheduled monitor and offline tests."""
    if lag_minutes < stale_after_minutes:
        return "CURRENT"
    if active_run:
        return "PROMOTION_ACTIVE"
    if latest_activity_age_minutes is not None and latest_activity_age_minutes < cooldown_minutes:
        return "COOLDOWN"
    return "DISPATCH_PROMOTION"


def load_repo_board() -> dict[str, Any]:
    with open(ROOT_BOARD, "r", encoding="utf-8") as source:
        payload = json.load(source)
    if not isinstance(payload, dict):
        raise ValueError("repository Upcoming board is not a JSON object")
    parse_timestamp(payload.get("generated_at"))
    return payload


def fetch_public_board() -> dict[str, Any]:
    query = urlencode({"_efootball_freshness_probe": str(time.time_ns())})
    request = Request(
        f"{PUBLIC_BASE}/data/unified_upcoming.json?{query}",
        headers={
            "Cache-Control": "no-cache, no-store, max-age=0",
            "Pragma": "no-cache",
            "User-Agent": "MatchSignal-Upcoming-Freshness-Monitor/1.0",
            "Accept": "application/json",
        },
    )
    try:
        with urlopen(request, timeout=15) as response:
            if response.status != 200:
                raise RuntimeError(f"public board returned HTTP {response.status}")
            payload = json.loads(response.read().decode("utf-8"))
    except (URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"could not verify the public Upcoming board: {exc}") from exc
    if not isinstance(payload, dict):
        raise RuntimeError("public Upcoming board response is not a JSON object")
    parse_timestamp(payload.get("generated_at"))
    return payload


def run_history(workflow: str) -> list[dict[str, Any]]:
    result = subprocess.run(
        [
            "gh", "run", "list", "--workflow", workflow, "--branch", "main",
            "--json", "databaseId,status,event,createdAt,conclusion", "--limit", "20",
        ],
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"could not inspect Actions history for {workflow}: "
            + (result.stderr.strip() or "gh run list failed")
        )
    try:
        rows = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"invalid Actions history for {workflow}: {exc}") from exc
    if not isinstance(rows, list):
        raise RuntimeError(f"Actions history for {workflow} was not a list")
    return [row for row in rows if isinstance(row, dict)]


def age_minutes(value: Any, now: datetime) -> float | None:
    try:
        return max(0.0, (now - parse_timestamp(value)).total_seconds() / 60.0)
    except (ValueError, TypeError):
        return None


def main() -> int:
    try:
        repo_board = load_repo_board()
        public_board = fetch_public_board()
        repo_time = parse_timestamp(repo_board.get("generated_at"))
        public_time = parse_timestamp(public_board.get("generated_at"))
        now = datetime.now(timezone.utc)
        lag_minutes = (repo_time - public_time).total_seconds() / 60.0

        all_runs: list[dict[str, Any]] = []
        for workflow in WORKFLOWS:
            all_runs.extend(run_history(workflow))
        active_runs = [
            row for row in all_runs
            if str(row.get("status") or "").lower() in ACTIVE_STATES
        ]
        activity_ages = [
            age for row in all_runs
            if (age := age_minutes(row.get("createdAt"), now)) is not None
        ]
        last_activity_age = min(activity_ages) if activity_ages else None
        decision = freshness_decision(
            lag_minutes,
            active_run=bool(active_runs),
            latest_activity_age_minutes=last_activity_age,
        )
        report = {
            "checked_at": now.isoformat(),
            "repo_board_generated_at": repo_time.isoformat(),
            "public_board_generated_at": public_time.isoformat(),
            "repo_board": board_counts(repo_board),
            "public_board": board_counts(public_board),
            "public_lag_minutes": round(lag_minutes, 2),
            "stale_after_minutes": STALE_AFTER_MINUTES,
            "promotion_cooldown_minutes": PROMOTION_COOLDOWN_MINUTES,
            "active_promotion_or_pages_runs": len(active_runs),
            "latest_promotion_or_pages_activity_age_minutes": (
                round(last_activity_age, 2) if last_activity_age is not None else None
            ),
            "decision": decision,
            "promotion_workflow": "builder-production-promotion.yml",
            "real_money_execution": False,
        }
        print(json.dumps(report, indent=2, sort_keys=True))

        if decision != "DISPATCH_PROMOTION":
            return 0

        dispatched = subprocess.run(
            ["gh", "workflow", "run", "builder-production-promotion.yml", "--ref", "main"],
            text=True,
            capture_output=True,
            check=False,
        )
        if dispatched.returncode != 0:
            print(
                "::error::Ordered production-promotion dispatch failed: "
                + (dispatched.stderr.strip() or "gh workflow run failed"),
                file=sys.stderr,
            )
            return 1
        print(
            "Dispatched the existing ordered board -> Builder -> Pages promotion because "
            f"the public board lagged the main board by {lag_minutes:.1f} minutes."
        )
        return 0
    except Exception as exc:
        print(f"::error::eFootball Upcoming deployment freshness check failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
