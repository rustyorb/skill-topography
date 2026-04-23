#!/usr/bin/env python3
"""CLI: collect telemetry batch."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from skill_topography.telemetry import TelemetryBatch


def main() -> int:
    parser = argparse.ArgumentParser(description="Collect skill topography telemetry")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    batch = TelemetryBatch()
    if args.dry_run:
        sessions = batch.scan_new_sessions()
        print(f"found={len(sessions)}")
        for s in sessions:
            print(f"- {s}")
        return 0

    summary = batch.process_batch()
    print(
        f"found={summary['sessions_found']} processed={summary['sessions_processed']} "
        f"situations={summary['total_situations']} activations={summary['total_activations']} "
        f"outcomes={summary['total_outcomes']} errors={len(summary['errors'])}"
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:  # noqa: BLE001
        print(f"telemetry_collector error: {exc}", file=sys.stderr)
        raise SystemExit(0)
