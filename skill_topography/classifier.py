"""Failure classifier for Skill Topography.

Maps failures to one of eight taxonomy modes using deterministic heuristics.
This classifier is intentionally transparent and auditable.
"""

from __future__ import annotations

import json
import re
from enum import Enum
from typing import Any


class FailureMode(str, Enum):
    BOUNDARY_UNDERSPECIFIED = "BOUNDARY_UNDERSPECIFIED"
    BOUNDARY_OVERSPECIFIED = "BOUNDARY_OVERSPECIFIED"
    CONTENT_MISALIGNED = "CONTENT_MISALIGNED"
    TOOL_SELECTION_ERROR = "TOOL_SELECTION_ERROR"
    CONTEXT_DECAY = "CONTEXT_DECAY"
    SKILL_INTERFERENCE = "SKILL_INTERFERENCE"
    PERCEPTION_MISMATCH = "PERCEPTION_MISMATCH"
    CASCADING_FAILURE = "CASCADING_FAILURE"


_INTERVENTION_MAP: dict[FailureMode, str] = {
    FailureMode.BOUNDARY_UNDERSPECIFIED: "tighten_activation_boundary",
    FailureMode.BOUNDARY_OVERSPECIFIED: "relax_activation_boundary",
    FailureMode.CONTENT_MISALIGNED: "patch_skill_content",
    FailureMode.TOOL_SELECTION_ERROR: "adjust_tool_guidance",
    FailureMode.CONTEXT_DECAY: "add_context_checkpoints",
    FailureMode.SKILL_INTERFERENCE: "clarify_scope_boundaries",
    FailureMode.PERCEPTION_MISMATCH: "improve_feature_detection",
    FailureMode.CASCADING_FAILURE: "insert_failure_isolation_recovery",
}


class FailureClassifier:
    """Rule-based classifier for skill failure modes."""

    def classify(self, outcome: dict[str, Any]) -> FailureMode:
        """Return highest-confidence failure mode for an outcome."""
        scores = {
            FailureMode.BOUNDARY_UNDERSPECIFIED: self._check_boundary_under(outcome),
            FailureMode.BOUNDARY_OVERSPECIFIED: self._check_boundary_over(outcome),
            FailureMode.CONTENT_MISALIGNED: self._check_content_misaligned(outcome),
            FailureMode.TOOL_SELECTION_ERROR: self._check_tool_selection(outcome),
            FailureMode.CONTEXT_DECAY: self._check_context_decay(outcome),
            FailureMode.SKILL_INTERFERENCE: self._check_skill_interference(outcome),
            FailureMode.PERCEPTION_MISMATCH: self._check_perception_mismatch(outcome),
            FailureMode.CASCADING_FAILURE: self._check_cascading_failure(outcome),
        }

        # deterministic tie-break order using enum declaration order
        best_mode = max(scores.items(), key=lambda item: item[1])[0]
        return best_mode

    def get_intervention_type(self, mode: FailureMode) -> str:
        """Map failure mode to intervention strategy key."""
        return _INTERVENTION_MAP[mode]

    def score_all(self, outcome: dict[str, Any]) -> dict[str, float]:
        """Return all mode scores for debugging and audit."""
        return {
            mode.value: fn(outcome)
            for mode, fn in (
                (FailureMode.BOUNDARY_UNDERSPECIFIED, self._check_boundary_under),
                (FailureMode.BOUNDARY_OVERSPECIFIED, self._check_boundary_over),
                (FailureMode.CONTENT_MISALIGNED, self._check_content_misaligned),
                (FailureMode.TOOL_SELECTION_ERROR, self._check_tool_selection),
                (FailureMode.CONTEXT_DECAY, self._check_context_decay),
                (FailureMode.SKILL_INTERFERENCE, self._check_skill_interference),
                (FailureMode.PERCEPTION_MISMATCH, self._check_perception_mismatch),
                (FailureMode.CASCADING_FAILURE, self._check_cascading_failure),
            )
        }

    def _check_boundary_under(self, outcome: dict[str, Any]) -> float:
        score = 0.0
        text = self._combined_text(outcome)
        result = (outcome.get("result") or "").upper()
        if result == "FAILURE":
            score += 0.2
        if self._has_any(text, ["wrong skill", "not applicable", "out of scope", "mismatch skill"]):
            score += 0.6

        skill = (outcome.get("skill_name") or "").lower()
        task = (outcome.get("task_type") or "").lower()
        if skill and task and not self._task_skill_alignment(skill, task):
            score += 0.35
        return min(1.0, score)

    def _check_boundary_over(self, outcome: dict[str, Any]) -> float:
        score = 0.0
        skill = outcome.get("skill_name")
        task = (outcome.get("task_type") or "").lower()
        if not skill or str(skill).lower() in {"none", "null", ""}:
            score += 0.55
            if task in {"coding", "devops", "research", "writing", "analysis"}:
                score += 0.35
        text = self._combined_text(outcome)
        if self._has_any(text, ["no skill", "did not activate", "fallback", "generic response"]):
            score += 0.25
        return min(1.0, score)

    def _check_content_misaligned(self, outcome: dict[str, Any]) -> float:
        score = 0.0
        result = (outcome.get("result") or "").upper()
        text = self._combined_text(outcome)
        if result in {"PARTIAL_SUCCESS", "FAILURE"}:
            score += 0.2
        if self._has_any(text, ["guidance", "instructions", "steps", "procedure", "workflow"]):
            score += 0.55
        if self._has_any(text, ["wrong approach", "bad plan", "misaligned"]):
            score += 0.25
        return min(1.0, score)

    def _check_tool_selection(self, outcome: dict[str, Any]) -> float:
        score = 0.0
        text = self._combined_text(outcome)
        if self._has_any(text, [
            "wrong tool",
            "tool error",
            "used browser",
            "used terminal",
            "tool mismatch",
            "permission denied",
            "unsupported tool",
        ]):
            score += 0.75
        # check obvious mismatch patterns
        if "api" in text and "browser" in text:
            score += 0.25
        return min(1.0, score)

    def _check_context_decay(self, outcome: dict[str, Any]) -> float:
        score = 0.0
        duration = self._safe_float(outcome.get("duration_seconds"))
        step = self._safe_int(outcome.get("failure_step"))
        if duration and duration > 300:
            score += 0.35
        if step and step > 3:
            score += 0.35
        text = self._combined_text(outcome)
        if self._has_any(text, ["lost context", "forgot", "drifted", "token limit", "context overflow"]):
            score += 0.45
        return min(1.0, score)

    def _check_skill_interference(self, outcome: dict[str, Any]) -> float:
        score = 0.0
        alternatives = self._parse_alternatives(outcome.get("considered_alternatives"))
        if len(alternatives) > 2:
            score += 0.45
        if self._alternatives_tight_confidence(alternatives):
            score += 0.35
        text = self._combined_text(outcome)
        if self._has_any(text, ["competing skills", "conflict", "interference", "oscillation"]):
            score += 0.35
        return min(1.0, score)

    def _check_perception_mismatch(self, outcome: dict[str, Any]) -> float:
        score = 0.0
        trigger = (outcome.get("activation_trigger") or "").lower()
        task = (outcome.get("task_type") or "").lower()
        if trigger and task and not self._trigger_matches_task(trigger, task):
            score += 0.6
        text = self._combined_text(outcome)
        if self._has_any(text, ["misread", "misclassified", "misinterpreted", "wrong assumption"]):
            score += 0.35
        return min(1.0, score)

    def _check_cascading_failure(self, outcome: dict[str, Any]) -> float:
        score = 0.0
        step = self._safe_int(outcome.get("failure_step"))
        text = self._combined_text(outcome)
        if step and step > 1:
            score += 0.25
        if self._has_any(text, ["cascade", "previous", "depends", "follow-on", "propagated"]):
            score += 0.65
        return min(1.0, score)

    def _combined_text(self, outcome: dict[str, Any]) -> str:
        parts: list[str] = []
        for key in ("error_type", "activation_trigger", "task_type", "skill_name", "result"):
            val = outcome.get(key)
            if val:
                parts.append(str(val))

        self_report = outcome.get("agent_self_report")
        if isinstance(self_report, dict):
            parts.append(json.dumps(self_report, ensure_ascii=False))
        elif self_report:
            parts.append(str(self_report))

        return " ".join(parts).lower()

    def _task_skill_alignment(self, skill_name: str, task_type: str) -> bool:
        if task_type == "coding":
            return any(k in skill_name for k in ["code", "dev", "debug", "test", "github", "skill"])
        if task_type == "devops":
            return any(k in skill_name for k in ["cron", "deploy", "server", "devops", "ops", "hermes"])
        if task_type == "research":
            return any(k in skill_name for k in ["research", "arxiv", "last30", "watch", "search"])
        if task_type == "writing":
            return any(k in skill_name for k in ["writing", "copy", "song", "post", "manifesto"])
        return True

    def _trigger_matches_task(self, trigger: str, task_type: str) -> bool:
        mapping = {
            "coding": ["code", "implement", "test", "bug", "repo"],
            "devops": ["cron", "service", "deploy", "server", "health"],
            "research": ["research", "search", "sources", "paper"],
            "writing": ["write", "copy", "draft", "style"],
            "analysis": ["analyze", "metrics", "compare", "evaluate"],
        }
        keywords = mapping.get(task_type, [])
        return any(k in trigger for k in keywords) if keywords else True

    def _has_any(self, text: str, needles: list[str]) -> bool:
        return any(n in text for n in needles)

    def _safe_float(self, value: Any) -> float | None:
        try:
            if value is None:
                return None
            return float(value)
        except (TypeError, ValueError):
            return None

    def _safe_int(self, value: Any) -> int | None:
        try:
            if value is None:
                return None
            return int(value)
        except (TypeError, ValueError):
            return None

    def _parse_alternatives(self, value: Any) -> list[dict[str, Any]]:
        if value is None:
            return []
        if isinstance(value, list):
            result: list[dict[str, Any]] = []
            for item in value:
                if isinstance(item, dict):
                    result.append(item)
                else:
                    result.append({"skill": str(item), "confidence": "UNKNOWN"})
            return result
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
                return self._parse_alternatives(parsed)
            except json.JSONDecodeError:
                chunks = [c.strip() for c in re.split(r"[,;]", value) if c.strip()]
                return [{"skill": c, "confidence": "UNKNOWN"} for c in chunks]
        return []

    def _alternatives_tight_confidence(self, alternatives: list[dict[str, Any]]) -> bool:
        conf_map = {"LOW": 0.3, "MEDIUM": 0.6, "HIGH": 0.9, "UNKNOWN": 0.5}
        vals: list[float] = []
        for alt in alternatives:
            c = str(alt.get("confidence", "UNKNOWN")).upper()
            vals.append(conf_map.get(c, 0.5))
        if len(vals) < 2:
            return False
        return max(vals) - min(vals) <= 0.2
