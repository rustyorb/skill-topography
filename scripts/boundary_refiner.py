#!/usr/bin/env python3
"""CLI: run refinement planning from unprocessed failures."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from skill_topography.classifier import FailureClassifier
from skill_topography.db import get_unprocessed_failures, init_db
from skill_topography.refiner import BoundaryRefiner


def main() -> int:
    conn = init_db()
    classifier = FailureClassifier()
    refiner = BoundaryRefiner(conn)

    failures = get_unprocessed_failures(conn)
    planned = []
    for failure in failures:
        mode = classifier.classify(failure)
        intervention = refiner.plan_intervention(failure, mode.value)
        planned.append(intervention)

    print(json.dumps({"planned": len(planned)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
