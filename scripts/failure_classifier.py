#!/usr/bin/env python3
"""CLI: classify unprocessed failures."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from skill_topography.classifier import FailureClassifier
from skill_topography.db import get_unprocessed_failures, init_db


def main() -> int:
    conn = init_db()
    classifier = FailureClassifier()
    failures = get_unprocessed_failures(conn)

    out = []
    for failure in failures:
        mode = classifier.classify(failure)
        out.append(
            {
                "outcome_id": failure.get("id"),
                "skill_name": failure.get("skill_name"),
                "mode": mode.value,
                "intervention": classifier.get_intervention_type(mode),
            }
        )

    print(json.dumps({"count": len(out), "items": out[:20]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
