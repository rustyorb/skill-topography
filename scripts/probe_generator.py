#!/usr/bin/env python3
"""CLI: generate/execute probes for open interventions."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from skill_topography.db import init_db
from skill_topography.probe import ProbeGenerator


def main() -> int:
    conn = init_db()
    probes = ProbeGenerator(conn)
    pending = probes.get_pending_probes()
    results = [probes.execute_probe(p) for p in pending]
    print(json.dumps({"pending": len(pending), "executed": len(results), "passed": sum(1 for r in results if r['passed'])}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
