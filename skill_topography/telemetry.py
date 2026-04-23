"""Telemetry ingestion for Skill Topography.

Parses Hermes sessions and cron output, extracts situation/activation/outcome
signals, and persists normalized telemetry to SQLite.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from skill_topography.config import LAST_SCAN_PATH, SESSIONS_DIR
from skill_topography.db import init_db, record_activation, record_outcome, record_situation

_TOOL_CALL_RE = re.compile(r"functions\.([a-zA-Z0-9_]+)")
_SKILL_LOAD_RE = re.compile(r'skill_view\([^\n]*name["\'=:\s]+([a-zA-Z0-9_:\-/]+)')
_REPORT_BLOCK_RE = re.compile(
    r"\[SKILL_TOPOGRAPHY_REPORT\](.*?)\[/SKILL_TOPOGRAPHY_REPORT\]",
    re.DOTALL,
)
_RESULT_RE = re.compile(r"\b(FULL_SUCCESS|PARTIAL_SUCCESS|FAILURE|ABORT)\b")
_FAILURE_MODE_RE = re.compile(
    r"\b(BOUNDARY_UNDERSPECIFIED|BOUNDARY_OVERSPECIFIED|CONTENT_MISALIGNED|"
    r"TOOL_SELECTION_ERROR|CONTEXT_DECAY|SKILL_INTERFERENCE|PERCEPTION_MISMATCH|"
    r"CASCADING_FAILURE)\b"
)


@dataclass(slots=True)
class ParsedReport:
    skill_used: str | None
    outcome: str | None
    failure_mode: str | None
    trigger: str | None
    confidence: str
    alternatives: list[str]
    failure_step: int | None = None
    error_type: str | None = None


class SituationCapture:
    """Extract structured context from session files."""

    def capture_from_session(self, session_dir: Path) -> dict[str, Any]:
        files = self._collect_session_text_files(session_dir)
        joined = "\n\n".join(f.read_text(errors="replace") for f in files)

        mtime = datetime.fromtimestamp(session_dir.stat().st_mtime, tz=timezone.utc)
        reports = [self._parse_report_block(m.group(1)) for m in _REPORT_BLOCK_RE.finditer(joined)]

        return {
            "session_id": session_dir.name,
            "task_type": self._infer_task_type(joined),
            "tools_available": sorted(set(_TOOL_CALL_RE.findall(joined))),
            "skills_loaded": sorted(set(_SKILL_LOAD_RE.findall(joined))),
            "context_occupancy": self._estimate_context_occupancy(joined),
            "time_features": {
                "hour": mtime.hour,
                "dow": mtime.weekday(),
                "is_weekend": mtime.weekday() >= 5,
                "iso": mtime.isoformat(),
            },
            "recent_history": [],
            "raw_length": len(joined),
            "reports": [asdict(r) for r in reports],
        }

    def capture_from_cron_output(self, output_dir: Path) -> dict[str, Any]:
        text_files = sorted(output_dir.glob("*.md")) + sorted(output_dir.glob("*.txt")) + sorted(output_dir.glob("*.log"))
        joined = "\n\n".join(f.read_text(errors="replace") for f in text_files)
        now = datetime.now(timezone.utc)
        reports = [self._parse_report_block(m.group(1)) for m in _REPORT_BLOCK_RE.finditer(joined)]
        return {
            "session_id": output_dir.name,
            "task_type": "cron_task",
            "tools_available": sorted(set(_TOOL_CALL_RE.findall(joined))),
            "skills_loaded": sorted(set(_SKILL_LOAD_RE.findall(joined))),
            "context_occupancy": self._estimate_context_occupancy(joined),
            "time_features": {
                "hour": now.hour,
                "dow": now.weekday(),
                "is_weekend": now.weekday() >= 5,
                "iso": now.isoformat(),
            },
            "recent_history": [],
            "raw_length": len(joined),
            "reports": [asdict(r) for r in reports],
        }

    def _collect_session_text_files(self, session_dir: Path) -> list[Path]:
        candidates = [
            *session_dir.glob("*.md"),
            *session_dir.glob("*.txt"),
            *session_dir.glob("*.log"),
            *session_dir.glob("*.json"),
            *session_dir.glob("*.jsonl"),
        ]
        files = sorted({p for p in candidates if p.is_file()})
        if not files:
            transcript = session_dir / "transcript.md"
            if transcript.exists():
                files = [transcript]
        return files

    def _infer_task_type(self, text: str) -> str:
        lowered = text.lower()[:2000]
        if any(k in lowered for k in ("implement", "code", "function", "class", "bug", "test")):
            return "coding"
        if any(k in lowered for k in ("cron", "deploy", "server", "service", "ops")):
            return "devops"
        if any(k in lowered for k in ("research", "analyze", "investigate", "compare")):
            return "research"
        if any(k in lowered for k in ("write", "draft", "copy", "post")):
            return "writing"
        return "general"

    def _estimate_context_occupancy(self, text: str) -> float:
        est_tokens = max(1.0, len(text) / 4.0)
        return min(1.0, est_tokens / 120_000.0)

    def _parse_report_block(self, block: str) -> ParsedReport:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        data: dict[str, Any] = {
            "skill_used": None,
            "outcome": None,
            "failure_mode": None,
            "trigger": None,
            "confidence": "MEDIUM",
            "alternatives": [],
            "failure_step": None,
            "error_type": None,
        }
        for ln in lines:
            key, _, val = ln.partition(":")
            if not _:
                continue
            key = key.strip().lower()
            val = val.strip()
            if key == "skill_used":
                data["skill_used"] = val
            elif key == "outcome":
                data["outcome"] = val
            elif key == "failure_mode":
                data["failure_mode"] = val
            elif key == "selection_confidence":
                data["confidence"] = val.upper()
            elif key == "trigger":
                data["trigger"] = val
            elif key == "considered_alternatives":
                data["alternatives"] = [x.strip() for x in val.split(",") if x.strip()]
            elif key == "failure_step":
                try:
                    data["failure_step"] = int(val)
                except ValueError:
                    data["failure_step"] = None
            elif key == "error_type":
                data["error_type"] = val

        if not data["outcome"]:
            m = _RESULT_RE.search(block)
            if m:
                data["outcome"] = m.group(1)
        if not data["failure_mode"]:
            m2 = _FAILURE_MODE_RE.search(block)
            if m2:
                data["failure_mode"] = m2.group(1)

        return ParsedReport(**data)


class ActivationRecorder:
    """Thin writer for activation records."""

    def __init__(self, conn: Any | None = None) -> None:
        self.conn = conn or init_db()

    def record(
        self,
        situation_id: str,
        skill_name: str,
        rank: int,
        trigger: str | None,
        confidence: str,
        alternatives: list[str],
        rejections: dict[str, str] | None,
    ) -> str:
        alt_objs = [{"skill": s, "confidence": "UNKNOWN"} for s in alternatives]
        return record_activation(
            self.conn,
            situation_id=situation_id,
            skill_name=skill_name,
            rank=rank,
            activation_trigger=trigger,
            confidence=confidence,
            considered_alternatives=alt_objs,
            rejected_reasons=rejections or {},
        )


class OutcomeRecorder:
    """Thin writer for outcome records."""

    def __init__(self, conn: Any | None = None) -> None:
        self.conn = conn or init_db()

    def record(
        self,
        activation_id: str,
        result: str,
        failure_mode: str | None,
        failure_step: int | None,
        error_type: str | None,
        self_report: dict[str, Any] | None,
        duration_seconds: float | None,
    ) -> str:
        return record_outcome(
            self.conn,
            activation_id=activation_id,
            result=result,
            failure_mode=failure_mode,
            failure_step=failure_step,
            error_type=error_type,
            agent_self_report=self_report,
            duration_seconds=duration_seconds,
        )


class TelemetryBatch:
    """Batch processor for extracting telemetry from new session directories."""

    def __init__(self, sessions_dir: Path | None = None) -> None:
        self.sessions_dir = sessions_dir or SESSIONS_DIR
        self.conn = init_db()
        self.capture = SituationCapture()

    def _load_last_scan(self) -> datetime | None:
        if not LAST_SCAN_PATH.exists():
            return None
        try:
            data = json.loads(LAST_SCAN_PATH.read_text())
            ts = data.get("last_scan")
            return datetime.fromisoformat(ts) if ts else None
        except Exception:
            return None

    def _save_last_scan(self, dt: datetime) -> None:
        LAST_SCAN_PATH.parent.mkdir(parents=True, exist_ok=True)
        LAST_SCAN_PATH.write_text(
            json.dumps(
                {"last_scan": dt.isoformat(), "updated_at": datetime.now(timezone.utc).isoformat()},
                indent=2,
            )
        )

    def scan_new_sessions(self) -> list[Path]:
        if not self.sessions_dir.exists():
            return []
        last_scan = self._load_last_scan()
        candidates = [p for p in self.sessions_dir.iterdir() if p.is_dir()]
        new_items: list[Path] = []
        for session_dir in sorted(candidates):
            try:
                mtime = datetime.fromtimestamp(session_dir.stat().st_mtime, tz=timezone.utc)
            except OSError:
                continue
            if last_scan is None or mtime > last_scan:
                new_items.append(session_dir)
        return new_items

    def _process_one(self, session_dir: Path) -> dict[str, Any]:
        captured = self.capture.capture_from_session(session_dir)

        situation_id = record_situation(
            self.conn,
            task_type=captured.get("task_type"),
            tools_available=captured.get("tools_available", []),
            context_occupancy=captured.get("context_occupancy"),
            time_features=captured.get("time_features", {}),
            recent_history=captured.get("recent_history", []),
            features_vector={
                "task_type": captured.get("task_type"),
                "tool_count": len(captured.get("tools_available", [])),
                "context_occupancy": captured.get("context_occupancy") or 0.0,
            },
        )

        activation_count = 0
        outcome_count = 0

        reports: list[dict[str, Any]] = captured.get("reports", [])
        if not reports and captured.get("skills_loaded"):
            # no explicit reports; create one inferred activation
            reports = [
                {
                    "skill_used": captured["skills_loaded"][0],
                    "outcome": None,
                    "failure_mode": None,
                    "trigger": "inferred_from_skill_load",
                    "confidence": "LOW",
                    "alternatives": captured["skills_loaded"][1:4],
                    "failure_step": None,
                    "error_type": None,
                }
            ]

        for report in reports:
            skill_used = report.get("skill_used")
            if not skill_used:
                continue
            activation_id = record_activation(
                self.conn,
                situation_id=situation_id,
                skill_name=skill_used,
                rank=1,
                activation_trigger=report.get("trigger"),
                confidence=report.get("confidence") or "MEDIUM",
                considered_alternatives=[{"skill": s, "confidence": "UNKNOWN"} for s in report.get("alternatives", [])],
                rejected_reasons={},
            )
            activation_count += 1

            outcome = report.get("outcome")
            if outcome:
                record_outcome(
                    self.conn,
                    activation_id=activation_id,
                    result=outcome,
                    failure_mode=report.get("failure_mode"),
                    failure_step=report.get("failure_step"),
                    error_type=report.get("error_type"),
                    agent_self_report={"source": "report_block"},
                    duration_seconds=None,
                )
                outcome_count += 1

        return {
            "session": session_dir.name,
            "situations": 1,
            "activations": activation_count,
            "outcomes": outcome_count,
        }

    def process_batch(self) -> dict[str, Any]:
        start = datetime.now(timezone.utc)
        sessions = self.scan_new_sessions()
        summary: dict[str, Any] = {
            "scan_time": start.isoformat(),
            "sessions_found": len(sessions),
            "sessions_processed": 0,
            "total_situations": 0,
            "total_activations": 0,
            "total_outcomes": 0,
            "details": [],
            "errors": [],
        }

        for session_dir in sessions:
            try:
                detail = self._process_one(session_dir)
                summary["details"].append(detail)
                summary["sessions_processed"] += 1
                summary["total_situations"] += detail["situations"]
                summary["total_activations"] += detail["activations"]
                summary["total_outcomes"] += detail["outcomes"]
            except Exception as exc:  # noqa: BLE001
                summary["errors"].append({"session": session_dir.name, "error": str(exc)})

        self._save_last_scan(start)
        return summary
