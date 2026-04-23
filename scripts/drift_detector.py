#!/usr/bin/env python3
"""CLI: run drift and pressure checks."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from skill_topography.db import init_db
from skill_topography.drift import DriftDetector


def main() -> int:
    conn = init_db()
    detector = DriftDetector(conn)
    alerts = detector.run_all_checks()
    print(json.dumps({"alerts": len(alerts), "items": alerts}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
