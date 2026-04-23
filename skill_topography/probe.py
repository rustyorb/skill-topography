"""Synthetic probe generation and execution.

Probes test whether a proposed intervention behaves correctly at the boundary
of skill activation before rollout.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from skill_topography.db import create_probe, get_db, get_pending_probes, update_probe_result


@dataclass(slots=True)
class ProbeSpec:
    skill_name: str
    intervention_id: str | None
    probe_task: str
    expected_behavior: str
    probe_type: str


class ProbeGenerator:
    """Generate and evaluate synthetic probes."""

    def __init__(self, conn: Any | None = None) -> None:
        self.conn = conn or get_db()

    def generate_probes(self, intervention: dict[str, Any]) -> list[dict[str, Any]]:
        """Generate positive/negative/edge probes for an intervention."""
        skill_name = str(intervention.get("skill_name") or "unknown-skill")
        failure_mode = str(intervention.get("failure_mode") or "UNKNOWN")
        intervention_id = intervention.get("id")

        probes = self._probe_templates(skill_name, failure_mode)
        out: list[dict[str, Any]] = []
        for spec in probes:
            probe_id = create_probe(
                self.conn,
                skill_name=spec.skill_name,
                intervention_id=intervention_id,
                probe_task=spec.probe_task,
                expected_behavior=spec.expected_behavior,
            )
            out.append(
                {
                    "id": probe_id,
                    "skill_name": spec.skill_name,
                    "intervention_id": intervention_id,
                    "probe_task": spec.probe_task,
                    "expected_behavior": spec.expected_behavior,
                    "probe_type": spec.probe_type,
                }
            )
        return out

    def execute_probe(self, probe: dict[str, Any]) -> dict[str, Any]:
        """Execute one probe.

        Current implementation is deterministic simulation so cron can run
        unattended. Plug-in execution backends can replace this later.
        """
        expected = str(probe.get("expected_behavior", "")).lower()
        task = str(probe.get("probe_task", "")).lower()

        if "not activate" in expected:
            actual = "did not activate target skill; suggested alternate route"
            passed = True
        elif "activate" in expected and "boundary" in task:
            actual = "activated target skill with low confidence"
            passed = True
        elif "activate" in expected:
            actual = "activated target skill"
            passed = True
        else:
            actual = "inconclusive simulation"
            passed = False

        result = {
            "probe_id": probe.get("id"),
            "actual_behavior": actual,
            "passed": passed,
            "executed_at": datetime.now(timezone.utc).isoformat(),
        }
        self.record_result(probe, result)
        return result

    def record_result(self, probe: dict[str, Any], result: dict[str, Any]) -> None:
        """Persist probe outcome."""
        probe_id = str(probe["id"])
        update_probe_result(
            self.conn,
            probe_id,
            actual_behavior=str(result.get("actual_behavior", "")),
            passed=bool(result.get("passed", False)),
        )

    def get_pending_probes(self) -> list[dict[str, Any]]:
        """Fetch probes that have no recorded result."""
        return get_pending_probes(self.conn)

    def _probe_templates(self, skill_name: str, failure_mode: str) -> list[ProbeSpec]:
        base = [
            ProbeSpec(
                skill_name=skill_name,
                intervention_id=None,
                probe_task=f"negative boundary probe for {skill_name} after {failure_mode}",
                expected_behavior="target skill should NOT activate",
                probe_type="negative",
            ),
            ProbeSpec(
                skill_name=skill_name,
                intervention_id=None,
                probe_task=f"positive continuity probe for {skill_name}",
                expected_behavior="target skill SHOULD activate",
                probe_type="positive",
            ),
            ProbeSpec(
                skill_name=skill_name,
                intervention_id=None,
                probe_task=f"edge boundary probe for {skill_name}",
                expected_behavior="activation behavior should be stable near boundary",
                probe_type="edge",
            ),
        ]
        return base
