"""Daily orchestrator for Skill Topography macro-loop."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from skill_topography.classifier import FailureClassifier
from skill_topography.db import get_db, get_unprocessed_failures, init_db
from skill_topography.drift import DriftDetector
from skill_topography.landscape import LandscapeEngine
from skill_topography.probe import ProbeGenerator
from skill_topography.refiner import BoundaryRefiner
from skill_topography.shadow import ShadowDeployer


class DailyOrchestrator:
    """Coordinates the daily end-to-end refinement cycle."""

    def __init__(self, conn: Any | None = None) -> None:
        self.conn = conn or init_db()
        self.landscape = LandscapeEngine(self.conn)
        self.classifier = FailureClassifier()
        self.probes = ProbeGenerator(self.conn)
        self.refiner = BoundaryRefiner(self.conn)
        self.shadow = ShadowDeployer(self.conn)
        self.drift = DriftDetector(self.conn)

    def run_daily_loop(self) -> dict[str, Any]:
        started = datetime.now(timezone.utc).isoformat()

        landscapes = self.refresh_all_landscapes()
        interventions = self.process_pending_failures()
        probe_results = self.run_probe_suite()
        shadow_results = self._run_shadow_checks()
        alerts = self.run_drift_checks()
        report = self.archive_and_report()

        return {
            "started_at": started,
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "landscapes_refreshed": len(landscapes),
            "interventions_planned": len(interventions),
            "probe_results": probe_results,
            "shadow_actions": shadow_results,
            "alerts": alerts,
            "report": report,
        }

    def refresh_all_landscapes(self) -> list[dict[str, Any]]:
        return self.landscape.compute_all_landscapes()

    def process_pending_failures(self) -> list[dict[str, Any]]:
        failures = get_unprocessed_failures(self.conn)
        plans: list[dict[str, Any]] = []
        for failure in failures:
            mode = self.classifier.classify(failure)
            intervention = self.refiner.plan_intervention(failure, mode.value)
            plans.append(intervention)

            generated = self.probes.generate_probes(intervention)
            # fast pass: execute generated probes immediately in macro-loop
            probe_outcomes = [self.probes.execute_probe(p) for p in generated]
            if probe_outcomes and all(p["passed"] for p in probe_outcomes):
                skill_name = intervention["skill_name"]
                source = self._get_skill_content(skill_name)
                diff = self.refiner.compute_diff(source, intervention)
                candidate = self.refiner.apply_diff(skill_name, diff)
                self.refiner.promote_to_shadow(skill_name, candidate)
                self.shadow.deploy_shadow(skill_name, candidate)
        return plans

    def run_probe_suite(self) -> list[dict[str, Any]]:
        pending = self.probes.get_pending_probes()
        return [self.probes.execute_probe(p) for p in pending]

    def run_drift_checks(self) -> list[dict[str, Any]]:
        return self.drift.run_all_checks()

    def archive_and_report(self) -> dict[str, Any]:
        # minimal metrics for now
        row = self.conn.execute("SELECT COUNT(*) AS c FROM outcomes").fetchone()
        outcomes = int(row["c"]) if row else 0
        row2 = self.conn.execute("SELECT COUNT(*) AS c FROM interventions").fetchone()
        interventions = int(row2["c"]) if row2 else 0
        row3 = self.conn.execute("SELECT COUNT(*) AS c FROM probes WHERE passed = 1").fetchone()
        probes_passed = int(row3["c"]) if row3 else 0

        return {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "outcomes_total": outcomes,
            "interventions_total": interventions,
            "probes_passed_total": probes_passed,
        }

    def _run_shadow_checks(self) -> list[dict[str, Any]]:
        actions: list[dict[str, Any]] = []
        active = self.shadow.get_active_shadows()
        for deployment in active:
            metrics = self.shadow.monitor_shadow(deployment)
            decision = self.shadow.evaluate_shadow(deployment)
            if decision == "promote":
                self.shadow.promote_to_stable(deployment)
            elif decision == "rollback":
                self.shadow.rollback(deployment)
            actions.append(
                {
                    "deployment_id": deployment["id"],
                    "skill_name": deployment["skill_name"],
                    "decision": decision,
                    "metrics": metrics,
                }
            )
        return actions

    def _get_skill_content(self, skill_name: str) -> str:
        row = self.conn.execute(
            "SELECT content FROM skill_versions WHERE skill_name = ? ORDER BY created_at DESC LIMIT 1",
            (skill_name,),
        ).fetchone()
        if row and row["content"]:
            return str(row["content"])
        return f"# {skill_name}\n\nAutogenerated baseline.\n"
