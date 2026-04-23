#!/usr/bin/env python3
"""CLI: monitor active shadow deployments."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from skill_topography.db import init_db
from skill_topography.shadow import ShadowDeployer


def main() -> int:
    parser = argparse.ArgumentParser(description="Shadow deployer monitor")
    parser.add_argument("--monitor", action="store_true")
    args = parser.parse_args()

    conn = init_db()
    deployer = ShadowDeployer(conn)

    active = deployer.get_active_shadows()
    actions = []
    for dep in active:
        metrics = deployer.monitor_shadow(dep)
        decision = deployer.evaluate_shadow(dep)
        if decision == "promote":
            deployer.promote_to_stable(dep)
        elif decision == "rollback":
            deployer.rollback(dep)
        actions.append({"id": dep["id"], "skill": dep["skill_name"], "decision": decision, "metrics": metrics})

    print(json.dumps({"active": len(active), "actions": actions}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
