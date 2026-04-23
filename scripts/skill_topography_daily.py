#!/usr/bin/env python3
"""CLI: run full daily Skill Topography loop."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from skill_topography.db import init_db
from skill_topography.orchestrator import DailyOrchestrator


def main() -> int:
    conn = init_db()
    orchestrator = DailyOrchestrator(conn)
    report = orchestrator.run_daily_loop()
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
