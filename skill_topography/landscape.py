"""Activation landscape engine for Skill Topography.

Learns which situation features attract or repel each skill activation.
Uses interpretable correlations (pure Python; no NumPy dependency).
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from skill_topography.db import get_db, list_skill_names, save_landscape


@dataclass(slots=True)
class FeatureExtractor:
    """Normalize a situation row to numeric features."""

    def extract(self, situation: dict[str, Any]) -> dict[str, float]:
        tools = self._normalize_tools(situation.get("tools_available"))
        time_features = self._parse_json_obj(situation.get("time_features"))
        history = self._parse_json_list(situation.get("recent_history"))

        task_type = (situation.get("task_type") or "general").strip().lower()
        hour = int(time_features.get("hour", 0) or 0)
        dow = int(time_features.get("dow", 0) or 0)

        out: dict[str, float] = {
            "tool_count": float(len(tools)),
            "has_web": 1.0 if any(t.startswith("web_") for t in tools) else 0.0,
            "has_terminal": 1.0 if "terminal" in tools else 0.0,
            "has_browser": 1.0 if any(t.startswith("browser_") for t in tools) else 0.0,
            "has_file_ops": 1.0 if any(t in {"read_file", "write_file", "patch", "search_files"} for t in tools) else 0.0,
            "context_size": float(situation.get("context_occupancy") or 0.0),
            "hour_of_day": hour / 23.0 if hour else 0.0,
            "is_weekend": 1.0 if dow >= 5 else 0.0,
            "recent_skill_names_count": float(len(history)),
        }

        out[f"task_type:{task_type}"] = 1.0
        return out

    def _normalize_tools(self, value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, list):
            return [str(x) for x in value]
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
                if isinstance(parsed, list):
                    return [str(x) for x in parsed]
            except json.JSONDecodeError:
                return [x.strip() for x in value.split(",") if x.strip()]
        return []

    def _parse_json_obj(self, value: Any) -> dict[str, Any]:
        if isinstance(value, dict):
            return value
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
                return parsed if isinstance(parsed, dict) else {}
            except json.JSONDecodeError:
                return {}
        return {}

    def _parse_json_list(self, value: Any) -> list[Any]:
        if isinstance(value, list):
            return value
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
                return parsed if isinstance(parsed, list) else []
            except json.JSONDecodeError:
                return []
        return []


class LandscapeEngine:
    """Compute per-skill activation landscapes from telemetry."""

    def __init__(self, conn: Any | None = None) -> None:
        self.conn = conn or get_db()
        self.features = FeatureExtractor()

    def compute_landscape(self, skill_name: str) -> dict[str, Any]:
        dataset = self._load_dataset()
        if not dataset:
            return {
                "skill_name": skill_name,
                "attractor_features": [],
                "repulsor_features": [],
                "boundary_conditions": [],
                "gradient_data": {},
                "sample_count": 0,
                "computed_at": datetime.now(timezone.utc).isoformat(),
            }

        feature_keys = sorted({k for row in dataset for k in row["features"].keys()})
        xs: dict[str, list[float]] = {k: [] for k in feature_keys}
        ys: list[float] = []

        for row in dataset:
            label = 1.0 if row["skill_name"] == skill_name else 0.0
            ys.append(label)
            for key in feature_keys:
                xs[key].append(float(row["features"].get(key, 0.0)))

        gradient_data: dict[str, float] = {}
        for key in feature_keys:
            gradient_data[key] = self._pearson(xs[key], ys)

        attractors = [
            {"feature": f, "correlation": c, "sample_count": len(ys)}
            for f, c in sorted(gradient_data.items(), key=lambda kv: kv[1], reverse=True)
            if c >= 0.12
        ]
        repulsors = [
            {"feature": f, "correlation": c, "sample_count": len(ys)}
            for f, c in sorted(gradient_data.items(), key=lambda kv: kv[1])
            if c <= -0.12
        ]

        boundary = self._derive_boundary_conditions(skill_name, gradient_data)

        return {
            "skill_name": skill_name,
            "attractor_features": attractors[:12],
            "repulsor_features": repulsors[:12],
            "boundary_conditions": boundary,
            "gradient_data": gradient_data,
            "sample_count": len(ys),
            "computed_at": datetime.now(timezone.utc).isoformat(),
        }

    def compute_all_landscapes(self) -> list[dict[str, Any]]:
        skills = list_skill_names(self.conn)
        landscapes: list[dict[str, Any]] = []
        for skill in skills:
            landscape = self.compute_landscape(skill)
            self.save_landscape(landscape)
            landscapes.append(landscape)
        return landscapes

    def detect_conflicts(self, landscape_a: dict[str, Any], landscape_b: dict[str, Any]) -> dict[str, Any] | None:
        map_a = {f["feature"]: float(f["correlation"]) for f in landscape_a.get("attractor_features", [])}
        map_b = {f["feature"]: float(f["correlation"]) for f in landscape_b.get("attractor_features", [])}
        overlap = sorted(set(map_a.keys()) & set(map_b.keys()))
        if not overlap:
            return None

        conflicts: list[dict[str, Any]] = []
        for feat in overlap:
            a = map_a[feat]
            b = map_b[feat]
            similarity = 1.0 - abs(a - b)
            if similarity >= 0.75:
                conflicts.append(
                    {
                        "feature": feat,
                        "a_corr": a,
                        "b_corr": b,
                        "similarity": round(similarity, 4),
                    }
                )
        if not conflicts:
            return None

        severity = "high" if len(conflicts) >= 4 else "medium" if len(conflicts) >= 2 else "low"
        return {
            "skill_a": landscape_a.get("skill_name"),
            "skill_b": landscape_b.get("skill_name"),
            "severity": severity,
            "overlap_count": len(conflicts),
            "overlap": conflicts,
        }

    def get_activation_gradient(self, situation_features: dict[str, Any], skill_name: str) -> float:
        landscape = self.load_landscape(skill_name)
        if not landscape:
            return 0.0

        gradients: dict[str, float] = landscape.get("gradient_data", {}) or {}
        if isinstance(gradients, str):
            try:
                gradients = json.loads(gradients)
            except json.JSONDecodeError:
                gradients = {}

        normalized = self.features.extract(situation_features)
        score = 0.0
        max_abs = 0.0
        for feature, weight in gradients.items():
            x = float(normalized.get(feature, 0.0))
            w = float(weight)
            score += x * w
            max_abs += abs(w)

        if max_abs == 0:
            return 0.0
        normalized_score = (score / max_abs + 1.0) / 2.0
        return max(0.0, min(1.0, normalized_score))

    def save_landscape(self, landscape: dict[str, Any]) -> None:
        save_landscape(self.conn, landscape)

    def load_landscape(self, skill_name: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT * FROM landscapes WHERE skill_name = ?",
            (skill_name,),
        ).fetchone()
        if row is None:
            return None

        data = dict(row)
        for key in ("activation_features", "repulsor_features", "boundary_conditions"):
            if isinstance(data.get(key), str):
                data[key] = json.loads(data[key])

        if isinstance(data.get("gradient_data"), bytes):
            data["gradient_data"] = json.loads(data["gradient_data"].decode("utf-8"))
        elif data.get("gradient_data") is None:
            data["gradient_data"] = {}

        # normalize aliases
        data["attractor_features"] = data.get("activation_features", [])
        data["sample_count"] = int(data.get("sample_count", 0))
        return data

    def _load_dataset(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            """
            SELECT a.skill_name, s.task_type, s.tools_available, s.context_occupancy,
                   s.time_features, s.recent_history
            FROM activations a
            JOIN situations s ON s.id = a.situation_id
            """
        ).fetchall()

        dataset: list[dict[str, Any]] = []
        for row in rows:
            r = dict(row)
            dataset.append({
                "skill_name": r["skill_name"],
                "features": self.features.extract(r),
            })
        return dataset

    def _derive_boundary_conditions(self, skill_name: str, gradients: dict[str, float]) -> list[dict[str, Any]]:
        conditions: list[dict[str, Any]] = []
        for feature, corr in sorted(gradients.items(), key=lambda kv: abs(kv[1]), reverse=True):
            abs_corr = abs(corr)
            if abs_corr < 0.07:
                continue
            operator = ">=" if corr > 0 else "<="
            threshold = 0.5 if feature.startswith("has_") or feature.startswith("task_type:") else 0.3
            conditions.append(
                {
                    "condition": f"{feature} {operator} {threshold}",
                    "confidence": round(min(0.98, abs_corr), 4),
                    "target_skill": skill_name,
                }
            )
            if len(conditions) >= 10:
                break
        return conditions

    def _pearson(self, xs: list[float], ys: list[float]) -> float:
        if len(xs) != len(ys) or len(xs) < 2:
            return 0.0
        mean_x = sum(xs) / len(xs)
        mean_y = sum(ys) / len(ys)

        num = 0.0
        den_x = 0.0
        den_y = 0.0
        for x, y in zip(xs, ys):
            dx = x - mean_x
            dy = y - mean_y
            num += dx * dy
            den_x += dx * dx
            den_y += dy * dy

        if den_x == 0.0 or den_y == 0.0:
            return 0.0
        return num / math.sqrt(den_x * den_y)
