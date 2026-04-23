"""Drift and pressure detection for skill ecosystem health."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from skill_topography.config import LANDSCAPES_DIR
from skill_topography.db import get_db, list_skill_names


class DriftDetector:
    """Detect drift, staleness, novelty, and complexity pressure."""

    def __init__(self, conn: Any | None = None) -> None:
        self.conn = conn or get_db()

    def detect_drift(self, skill_name: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT * FROM landscapes WHERE skill_name = ?",
            (skill_name,),
        ).fetchone()
        if row is None:
            return None

        current = self._parse_gradient(row["gradient_data"])
        hist_path = LANDSCAPES_DIR / f"{skill_name}.json"
        if not hist_path.exists():
            hist_path.write_text(json.dumps({"gradient_data": current, "updated_at": datetime.now(timezone.utc).isoformat()}, indent=2))
            return None

        previous = json.loads(hist_path.read_text()).get("gradient_data", {})
        keys = sorted(set(current) | set(previous))
        if not keys:
            return None

        delta = sum(abs(float(current.get(k, 0.0)) - float(previous.get(k, 0.0))) for k in keys) / len(keys)
        hist_path.write_text(json.dumps({"gradient_data": current, "updated_at": datetime.now(timezone.utc).isoformat()}, indent=2))

        if delta < 0.12:
            return None

        return {
            "type": "drift",
            "skill_name": skill_name,
            "delta": round(delta, 4),
            "severity": "high" if delta >= 0.25 else "medium",
            "detected_at": datetime.now(timezone.utc).isoformat(),
        }

    def detect_staleness(self, skill_name: str) -> dict[str, Any] | None:
        latest = self.conn.execute(
            "SELECT * FROM skill_versions WHERE skill_name = ? ORDER BY created_at DESC LIMIT 1",
            (skill_name,),
        ).fetchone()
        if latest is None:
            return None

        created = datetime.fromisoformat(latest["created_at"])
        age_days = (datetime.now(timezone.utc) - created).days
        if age_days < 14:
            return None

        rows = self.conn.execute(
            """
            SELECT o.result
            FROM outcomes o
            JOIN activations a ON a.id = o.activation_id
            WHERE a.skill_name = ? AND o.created_at >= ?
            """,
            (skill_name, (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()),
        ).fetchall()
        total = len(rows)
        if total < 5:
            return None

        fails = sum(1 for r in rows if r["result"] in {"FAILURE", "ABORT"})
        rate = fails / total
        if rate < 0.25:
            return None

        return {
            "type": "staleness",
            "skill_name": skill_name,
            "age_days": age_days,
            "failure_rate_7d": round(rate, 4),
            "severity": "high" if rate >= 0.4 else "medium",
            "detected_at": datetime.now(timezone.utc).isoformat(),
        }

    def detect_novelty_pressure(self, skill_name: str) -> dict[str, Any] | None:
        since = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
        row = self.conn.execute(
            "SELECT COUNT(*) AS c FROM activations WHERE skill_name = ? AND created_at >= ?",
            (skill_name, since),
        ).fetchone()
        count = int(row["c"])
        if count >= 3:
            return None
        return {
            "type": "novelty_pressure",
            "skill_name": skill_name,
            "activations_30d": count,
            "severity": "medium" if count > 0 else "high",
            "detected_at": datetime.now(timezone.utc).isoformat(),
        }

    def detect_complexity_pressure(self, skill_name: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT boundary_conditions FROM landscapes WHERE skill_name = ?",
            (skill_name,),
        ).fetchone()
        if row is None:
            return None
        try:
            boundary = json.loads(row["boundary_conditions"] or "[]")
        except json.JSONDecodeError:
            boundary = []
        count = len(boundary)
        if count <= 15:
            return None
        return {
            "type": "complexity_pressure",
            "skill_name": skill_name,
            "boundary_condition_count": count,
            "severity": "high" if count > 25 else "medium",
            "detected_at": datetime.now(timezone.utc).isoformat(),
        }

    def run_all_checks(self) -> list[dict[str, Any]]:
        alerts: list[dict[str, Any]] = []
        for skill in list_skill_names(self.conn):
            for fn in (
                self.detect_drift,
                self.detect_staleness,
                self.detect_novelty_pressure,
                self.detect_complexity_pressure,
            ):
                result = fn(skill)
                if result:
                    alerts.append(result)
        return alerts

    def _parse_gradient(self, gradient_blob: Any) -> dict[str, float]:
        if gradient_blob is None:
            return {}
        if isinstance(gradient_blob, bytes):
            try:
                parsed = json.loads(gradient_blob.decode("utf-8"))
            except Exception:
                return {}
        elif isinstance(gradient_blob, str):
            try:
                parsed = json.loads(gradient_blob)
            except json.JSONDecodeError:
                return {}
        elif isinstance(gradient_blob, dict):
            parsed = gradient_blob
        else:
            return {}
        out: dict[str, float] = {}
        for k, v in parsed.items():
            try:
                out[k] = float(v)
            except (TypeError, ValueError):
                continue
        return out
