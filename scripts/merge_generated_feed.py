"""Merge generated auxiliary prediction rows into the latest main feed.

Writers using GITHUB_TOKEN can finish after another workflow has published newer
predictions. This helper makes the final publication additive: latest main wins
for existing event IDs; only genuinely new rows from the auxiliary job are added.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def load(path: Path):
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, list):
        raise ValueError(f"{path} is not a list")
    return value


def main():
    if len(sys.argv) != 3:
        raise SystemExit("usage: merge_generated_feed.py latest.json generated.json")
    latest_path, generated_path = map(Path, sys.argv[1:])
    latest = load(latest_path)
    generated = load(generated_path)
    by_id = {str(r.get("event_id")): r for r in latest if r.get("event_id")}
    added = 0
    corrected = 0
    for row in generated:
        event_id = str(row.get("event_id") or "")
        if not event_id:
            continue
        if event_id in by_id:
            coverage = row.get("coverage") or {}
            if (
                str(row.get("sport") or "").lower() == "tennis"
                and coverage.get("tour_identity_corrected") is True
            ):
                # A source-confirmed tour correction is the one intentional
                # same-ID update allowed through this otherwise additive merge.
                # The forward generator preserves provider market fields.
                by_id[event_id] = row
                corrected += 1
            continue
        by_id[event_id] = row
        added += 1
    merged = sorted(by_id.values(), key=lambda r: (str(r.get("start_time") or ""), str(r.get("sport") or ""), str(r.get("player_1") or "")))
    generated_path.write_text(json.dumps(merged, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"latest_rows": len(latest), "generated_rows": len(generated), "final_rows": len(merged), "added_rows": added, "tour_identity_corrections": corrected}, indent=2))


if __name__ == "__main__":
    main()
