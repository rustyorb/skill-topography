"""Shadow deployment manager.

Controls candidate-vs-stable comparison period before promotion.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

from skill_topography.db import get_db, get_recent_outcomes, set_skill_version_status


class ShadowDeployer:
    """Manage shadow deployments and promotion/rollback decisions."""

    def __init__(self, conn: Any | None = None) -> None:
        self.conn = conn or get_db()

    def deploy_shadow(self, skill_name: str, candidate: dict[str, Any]) -> dict[str, Any]:
        deployment_id = candidate.get("deployment_id") or candidate.get("version")
        start = datetime.now(timezone.utc)
        end = start + timedelta(hours=24)

        baseline = self._baseline_metrics(skill_name)
        self.conn.execute(
            """
            INSERT INTO shadow_deployments (
                id, skill_name, candidate_version, started_at, ends_at,
                status, old_baseline_json, shadow_metrics_json, decision
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                status=excluded.status,
                started_at=excluded.started_at,
                ends_at=excluded.ends_at,
                old_baseline_json=excluded.old_baseline_json,
                shadow_metrics_json=excluded.shadow_metrics_json,
                decision=NULL
            """,
            (
                str(deployment_id),
                skill_name,
                candidate["version"],
                start.isoformat(),
                end.isoformat(),
                "active",
                json.dumps(baseline),
                json.dumps({"events": 0}),
                None,
            ),
        )
        self.conn.commit()

        set_skill_version_status(self.conn, skill_name, candidate["version"], "SHADOW")

        return {
            "id": str(deployment_id),
            "skill_name": skill_name,
            "candidate_version": candidate["version"],
            "status": "active",
            "started_at": start.isoformat(),
            "ends_at": end.isoformat(),
        }

    def monitor_shadow(self, deployment: dict[str, Any]) -> dict[str, Any]:
        skill = deployment["skill_name"]
        started_at = datetime.fromisoformat(deployment["started_at"])

        # lightweight proxy: evaluate current outcomes for this skill since start
        rows = self.conn.execute(
            """
            SELECT o.result
            FROM outcomes o
            JOIN activations a ON a.id = o.activation_id
            WHERE a.skill_name = ? AND o.created_at >= ?
            """,
            (skill, started_at.isoformat()),
        ).fetchall()

        total = len(rows)
        failures = sum(1 for r in rows if r["result"] in {"FAILURE", "ABORT"})
        partials = sum(1 for r in rows if r["result"] == "PARTIAL_SUCCESS")
        metrics = {
            "events": total,
            "failures": failures,
            "partials": partials,
            "failure_rate": (failures / total) if total else 0.0,
            "partial_rate": (partials / total) if total else 0.0,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }

        self.conn.execute(
            "UPDATE shadow_deployments SET shadow_metrics_json = ? WHERE id = ?",
            (json.dumps(metrics), deployment["id"]),
        )
        self.conn.commit()
        return metrics

    def evaluate_shadow(self, deployment: dict[str, Any]) -> str:
        """Return 'promote', 'rollback', or 'extend'."""
        row = self.conn.execute(
            "SELECT old_baseline_json, shadow_metrics_json, ends_at FROM shadow_deployments WHERE id = ?",
            (deployment["id"],),
        ).fetchone()
        if row is None:
            return "rollback"

        baseline = json.loads(row["old_baseline_json"] or "{}")
        metrics = json.loads(row["shadow_metrics_json"] or "{}")
        ends_at = datetime.fromisoformat(row["ends_at"])

        now = datetime.now(timezone.utc)
        if now < ends_at and metrics.get("events", 0) < 5:
            return "extend"

        baseline_fail = float(baseline.get("failure_rate", 0.0))
        shadow_fail = float(metrics.get("failure_rate", 0.0))

        if shadow_fail <= baseline_fail + 0.02:
            return "promote"
        return "rollback"

    def promote_to_stable(self, deployment: dict[str, Any]) -> None:
        skill = deployment["skill_name"]
        version = deployment["candidate_version"]

        # archive old stable versions
        self.conn.execute(
            "UPDATE skill_versions SET status = 'ARCHIVED' WHERE skill_name = ? AND status = 'STABLE'",
            (skill,),
        )
        set_skill_version_status(self.conn, skill, version, "STABLE")

        self.conn.execute(
            "UPDATE shadow_deployments SET status = 'closed', decision = 'promote' WHERE id = ?",
            (deployment["id"],),
        )
        self.conn.commit()

    def rollback(self, deployment: dict[str, Any]) -> None:
        skill = deployment["skill_name"]
        version = deployment["candidate_version"]
        set_skill_version_status(self.conn, skill, version, "ARCHIVED")
        self.conn.execute(
            "UPDATE shadow_deployments SET status = 'closed', decision = 'rollback' WHERE id = ?",
            (deployment["id"],),
        )
        self.conn.commit()

    def get_active_shadows(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM shadow_deployments WHERE status = 'active' ORDER BY started_at"
        ).fetchall()
        return [dict(r) for r in rows]

    def _baseline_metrics(self, skill_name: str) -> dict[str, Any]:
        rows = self.conn.execute(
            """
            SELECT o.result
            FROM outcomes o
            JOIN activations a ON a.id = o.activation_id
            WHERE a.skill_name = ?
            ORDER BY o.created_at DESC
            LIMIT 200
            """,
            (skill_name,),
        ).fetchall()
        total = len(rows)
        failures = sum(1 for r in rows if r["result"] in {"FAILURE", "ABORT"})
        return {
            "sample": total,
            "failure_rate": (failures / total) if total else 0.0,
        }
