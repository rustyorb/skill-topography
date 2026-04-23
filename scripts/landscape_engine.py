#!/usr/bin/env python3
"""CLI: compute skill activation landscapes."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from skill_topography.db import init_db
from skill_topography.landscape import LandscapeEngine


def main() -> int:
    parser = argparse.ArgumentParser(description="Compute skill landscapes")
    parser.add_argument("--skill", help="specific skill name")
    args = parser.parse_args()

    conn = init_db()
    engine = LandscapeEngine(conn)

    if args.skill:
        landscape = engine.compute_landscape(args.skill)
        engine.save_landscape(landscape)
        print(json.dumps({"skill": args.skill, "sample_count": landscape["sample_count"]}))
    else:
        all_landscapes = engine.compute_all_landscapes()
        print(json.dumps({"count": len(all_landscapes)}))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
