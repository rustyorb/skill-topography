"""SQLite storage layer for Skill Topography.

Schema tracks: situations, skill activations, outcomes, intervention planning,
probe verification, version history, and computed activation landscapes.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from skill_topography.config import DB_PATH

_CONNECTION: sqlite3.Connection | None = None
_CONNECTION_PATH: str | None = None


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id() -> str:
    return str(uuid.uuid4())


def _to_json(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False)


def _from_json(value: Any) -> Any:
    if value is None:
        return None
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return value


def _to_blob_json(value: Any) -> bytes | None:
    if value is None:
        return None
    return json.dumps(value, ensure_ascii=False).encode("utf-8")


def _from_blob_json(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, bytes):
        try:
            return json.loads(value.decode("utf-8"))
        except Exception:
            return value
    return value


def get_db(db_path: Path | str | None = None) -> sqlite3.Connection:
    """Return an SQLite connection with WAL mode and row access by column name."""
    global _CONNECTION, _CONNECTION_PATH

    target = str(db_path or DB_PATH)

    if _CONNECTION is None or _CONNECTION_PATH != target:
        if _CONNECTION is not None:
            _CONNECTION.close()
        conn = sqlite3.connect(target)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA synchronous=NORMAL")
        _CONNECTION = conn
        _CONNECTION_PATH = target

    return _CONNECTION


def close_db() -> None:
    """Close current global connection."""
    global _CONNECTION, _CONNECTION_PATH
    if _CONNECTION is not None:
        _CONNECTION.close()
    _CONNECTION = None
    _CONNECTION_PATH = None


_SCHEMA = """
CREATE TABLE IF NOT EXISTS situations (
  id TEXT PRIMARY KEY,
  task_type TEXT,
  tools_available TEXT,
  context_occupancy REAL,
  time_features TEXT,
  recent_history TEXT,
  features_vector BLOB,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS activations (
  id TEXT PRIMARY KEY,
  situation_id TEXT REFERENCES situations(id) ON DELETE CASCADE,
  skill_name TEXT,
  rank INTEGER,
  activation_trigger TEXT,
  confidence TEXT,
  considered_alternatives TEXT,
  rejected_reasons TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS outcomes (
  id TEXT PRIMARY KEY,
  activation_id TEXT REFERENCES activations(id) ON DELETE CASCADE,
  result TEXT NOT NULL,
  failure_mode TEXT,
  failure_step INTEGER,
  error_type TEXT,
  agent_self_report TEXT,
  duration_seconds REAL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS skill_versions (
  skill_name TEXT NOT NULL,
  version TEXT NOT NULL,
  content TEXT,
  status TEXT NOT NULL,
  created_at TEXT NOT NULL,
  failure_context TEXT,
  PRIMARY KEY (skill_name, version)
);

CREATE TABLE IF NOT EXISTS probes (
  id TEXT PRIMARY KEY,
  skill_name TEXT NOT NULL,
  intervention_id TEXT,
  probe_task TEXT NOT NULL,
  expected_behavior TEXT,
  actual_behavior TEXT,
  passed INTEGER,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS interventions (
  id TEXT PRIMARY KEY,
  outcome_id TEXT REFERENCES outcomes(id) ON DELETE SET NULL,
  failure_mode TEXT NOT NULL,
  intervention_type TEXT NOT NULL,
  proposed_diff TEXT,
  status TEXT NOT NULL,
  created_at TEXT NOT NULL,
  applied_at TEXT
);

CREATE TABLE IF NOT EXISTS landscapes (
  skill_name TEXT PRIMARY KEY,
  activation_features TEXT,
  repulsor_features TEXT,
  boundary_conditions TEXT,
  gradient_data BLOB,
  sample_count INTEGER NOT NULL,
  last_updated TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS shadow_deployments (
  id TEXT PRIMARY KEY,
  skill_name TEXT NOT NULL,
  candidate_version TEXT NOT NULL,
  started_at TEXT NOT NULL,
  ends_at TEXT NOT NULL,
  status TEXT NOT NULL,
  old_baseline_json TEXT,
  shadow_metrics_json TEXT,
  decision TEXT
);

CREATE INDEX IF NOT EXISTS idx_activations_skill ON activations(skill_name);
CREATE INDEX IF NOT EXISTS idx_activations_situation ON activations(situation_id);
CREATE INDEX IF NOT EXISTS idx_outcomes_activation ON outcomes(activation_id);
CREATE INDEX IF NOT EXISTS idx_outcomes_failure_mode ON outcomes(failure_mode);
CREATE INDEX IF NOT EXISTS idx_outcomes_created_at ON outcomes(created_at);
CREATE INDEX IF NOT EXISTS idx_interventions_outcome ON interventions(outcome_id);
CREATE INDEX IF NOT EXISTS idx_probes_intervention ON probes(intervention_id);
"""


def init_db(db_path: Path | str | None = None) -> sqlite3.Connection:
    """Initialize all tables. Safe to call repeatedly."""
    conn = get_db(db_path)
    conn.executescript(_SCHEMA)
    conn.commit()
    return conn


def record_situation(
    conn: sqlite3.Connection,
    *,
    task_type: str | None = None,
    tools_available: list[str] | None = None,
    context_occupancy: float | None = None,
    time_features: dict[str, Any] | None = None,
    recent_history: list[str] | None = None,
    features_vector: dict[str, Any] | None = None,
    situation_id: str | None = None,
) -> str:
    sid = situation_id or _new_id()
    conn.execute(
        """INSERT INTO situations (
            id, task_type, tools_available, context_occupancy,
            time_features, recent_history, features_vector, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            sid,
            task_type,
            _to_json(tools_available or []),
            context_occupancy,
            _to_json(time_features or {}),
            _to_json(recent_history or []),
            _to_blob_json(features_vector or {}),
            _now_iso(),
        ),
    )
    conn.commit()
    return sid


def record_activation(
    conn: sqlite3.Connection,
    *,
    situation_id: str,
    skill_name: str | None,
    rank: int = 1,
    activation_trigger: str | None = None,
    confidence: str = "MEDIUM",
    considered_alternatives: list[dict[str, Any]] | list[str] | None = None,
    rejected_reasons: dict[str, Any] | None = None,
    activation_id: str | None = None,
) -> str:
    aid = activation_id or _new_id()
    conn.execute(
        """INSERT INTO activations (
            id, situation_id, skill_name, rank, activation_trigger,
            confidence, considered_alternatives, rejected_reasons, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            aid,
            situation_id,
            skill_name,
            rank,
            activation_trigger,
            confidence,
            _to_json(considered_alternatives or []),
            _to_json(rejected_reasons or {}),
            _now_iso(),
        ),
    )
    conn.commit()
    return aid


def record_outcome(
    conn: sqlite3.Connection,
    *,
    activation_id: str,
    result: str,
    failure_mode: str | None = None,
    failure_step: int | None = None,
    error_type: str | None = None,
    agent_self_report: dict[str, Any] | str | None = None,
    duration_seconds: float | None = None,
    outcome_id: str | None = None,
) -> str:
    oid = outcome_id or _new_id()
    conn.execute(
        """INSERT INTO outcomes (
            id, activation_id, result, failure_mode, failure_step,
            error_type, agent_self_report, duration_seconds, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            oid,
            activation_id,
            result,
            failure_mode,
            failure_step,
            error_type,
            _to_json(agent_self_report),
            duration_seconds,
            _now_iso(),
        ),
    )
    conn.commit()
    return oid


def get_recent_outcomes(
    conn: sqlite3.Connection,
    *,
    limit: int = 50,
    result_filter: str | None = None,
) -> list[dict[str, Any]]:
    """Return recent outcomes with activation and situation context."""
    query = """
        SELECT
            o.*, a.skill_name, a.rank, a.activation_trigger, a.confidence,
            a.considered_alternatives, a.rejected_reasons,
            s.task_type, s.tools_available, s.context_occupancy,
            s.time_features, s.recent_history, s.features_vector
        FROM outcomes o
        JOIN activations a ON o.activation_id = a.id
        JOIN situations s ON a.situation_id = s.id
    """
    params: list[Any] = []
    if result_filter:
        query += " WHERE o.result = ?"
        params.append(result_filter)
    query += " ORDER BY o.created_at DESC LIMIT ?"
    params.append(limit)

    rows = conn.execute(query, params).fetchall()
    return [_row_to_dict(r) for r in rows]


def get_unprocessed_failures(conn: sqlite3.Connection, *, limit: int = 200) -> list[dict[str, Any]]:
    """Return failure/partial outcomes that don't have interventions yet."""
    rows = conn.execute(
        """
        SELECT
            o.*, a.skill_name, a.rank, a.activation_trigger, a.confidence,
            a.considered_alternatives, a.rejected_reasons,
            s.task_type, s.tools_available, s.context_occupancy,
            s.time_features, s.recent_history, s.features_vector
        FROM outcomes o
        JOIN activations a ON o.activation_id = a.id
        JOIN situations s ON a.situation_id = s.id
        LEFT JOIN interventions i ON i.outcome_id = o.id
        WHERE o.result IN ('FAILURE', 'PARTIAL_SUCCESS', 'ABORT')
          AND i.id IS NULL
        ORDER BY o.created_at DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [_row_to_dict(r) for r in rows]


def get_skill_landscape(conn: sqlite3.Connection, skill_name: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM landscapes WHERE skill_name = ?",
        (skill_name,),
    ).fetchone()
    if row is None:
        return None
    return _row_to_dict(row)


def save_landscape(conn: sqlite3.Connection, landscape: dict[str, Any]) -> None:
    """Upsert landscape model for a skill."""
    conn.execute(
        """
        INSERT INTO landscapes (
            skill_name, activation_features, repulsor_features,
            boundary_conditions, gradient_data, sample_count, last_updated
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(skill_name) DO UPDATE SET
            activation_features=excluded.activation_features,
            repulsor_features=excluded.repulsor_features,
            boundary_conditions=excluded.boundary_conditions,
            gradient_data=excluded.gradient_data,
            sample_count=excluded.sample_count,
            last_updated=excluded.last_updated
        """,
        (
            landscape["skill_name"],
            _to_json(landscape.get("attractor_features") or landscape.get("activation_features") or []),
            _to_json(landscape.get("repulsor_features") or []),
            _to_json(landscape.get("boundary_conditions") or []),
            _to_blob_json(landscape.get("gradient_data") or {}),
            int(landscape.get("sample_count", 0)),
            landscape.get("computed_at") or landscape.get("last_updated") or _now_iso(),
        ),
    )
    conn.commit()


def list_skill_names(conn: sqlite3.Connection) -> list[str]:
    rows = conn.execute(
        "SELECT DISTINCT skill_name FROM activations WHERE skill_name IS NOT NULL ORDER BY skill_name"
    ).fetchall()
    return [r["skill_name"] for r in rows]


def get_activations_for_skill(conn: sqlite3.Connection, skill_name: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT
            a.*, s.task_type, s.tools_available, s.context_occupancy,
            s.time_features, s.recent_history, s.features_vector
        FROM activations a
        JOIN situations s ON a.situation_id = s.id
        WHERE a.skill_name = ?
        ORDER BY a.created_at
        """,
        (skill_name,),
    ).fetchall()
    return [_row_to_dict(r) for r in rows]


def create_intervention(
    conn: sqlite3.Connection,
    *,
    outcome_id: str | None,
    failure_mode: str,
    intervention_type: str,
    proposed_diff: str,
    status: str = "PROPOSED",
    intervention_id: str | None = None,
) -> str:
    iid = intervention_id or _new_id()
    conn.execute(
        """
        INSERT INTO interventions (
            id, outcome_id, failure_mode, intervention_type,
            proposed_diff, status, created_at, applied_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (iid, outcome_id, failure_mode, intervention_type, proposed_diff, status, _now_iso(), None),
    )
    conn.commit()
    return iid


def update_intervention_status(
    conn: sqlite3.Connection,
    intervention_id: str,
    status: str,
    *,
    applied: bool = False,
) -> None:
    applied_at = _now_iso() if applied else None
    conn.execute(
        "UPDATE interventions SET status = ?, applied_at = COALESCE(applied_at, ?) WHERE id = ?",
        (status, applied_at, intervention_id),
    )
    conn.commit()


def create_probe(
    conn: sqlite3.Connection,
    *,
    skill_name: str,
    intervention_id: str | None,
    probe_task: str,
    expected_behavior: str,
    probe_id: str | None = None,
) -> str:
    pid = probe_id or _new_id()
    conn.execute(
        """
        INSERT INTO probes (
            id, skill_name, intervention_id, probe_task,
            expected_behavior, actual_behavior, passed, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (pid, skill_name, intervention_id, probe_task, expected_behavior, None, None, _now_iso()),
    )
    conn.commit()
    return pid


def update_probe_result(
    conn: sqlite3.Connection,
    probe_id: str,
    *,
    actual_behavior: str,
    passed: bool,
) -> None:
    conn.execute(
        "UPDATE probes SET actual_behavior = ?, passed = ? WHERE id = ?",
        (actual_behavior, 1 if passed else 0, probe_id),
    )
    conn.commit()


def get_pending_probes(conn: sqlite3.Connection, *, limit: int = 100) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM probes WHERE passed IS NULL ORDER BY created_at LIMIT ?",
        (limit,),
    ).fetchall()
    return [_row_to_dict(r) for r in rows]


def upsert_skill_version(
    conn: sqlite3.Connection,
    *,
    skill_name: str,
    version: str,
    content: str,
    status: str,
    failure_context: dict[str, Any] | None = None,
) -> None:
    conn.execute(
        """
        INSERT INTO skill_versions (skill_name, version, content, status, created_at, failure_context)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(skill_name, version) DO UPDATE SET
            content=excluded.content,
            status=excluded.status,
            failure_context=excluded.failure_context
        """,
        (skill_name, version, content, status, _now_iso(), _to_json(failure_context or {})),
    )
    conn.commit()


def get_latest_skill_version(conn: sqlite3.Connection, skill_name: str) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT * FROM skill_versions
        WHERE skill_name = ?
        ORDER BY created_at DESC
        LIMIT 1
        """,
        (skill_name,),
    ).fetchone()
    return _row_to_dict(row) if row else None


def set_skill_version_status(conn: sqlite3.Connection, skill_name: str, version: str, status: str) -> None:
    conn.execute(
        "UPDATE skill_versions SET status = ? WHERE skill_name = ? AND version = ?",
        (status, skill_name, version),
    )
    conn.commit()


def list_candidate_versions(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM skill_versions WHERE status IN ('CANDIDATE', 'SHADOW') ORDER BY created_at"
    ).fetchall()
    return [_row_to_dict(r) for r in rows]


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)

    json_cols = {
        "tools_available",
        "time_features",
        "recent_history",
        "considered_alternatives",
        "rejected_reasons",
        "agent_self_report",
        "failure_context",
        "activation_features",
        "repulsor_features",
        "boundary_conditions",
        "old_baseline_json",
        "shadow_metrics_json",
    }
    blob_cols = {"features_vector", "gradient_data"}

    for col in json_cols:
        if col in data:
            data[col] = _from_json(data[col])
    for col in blob_cols:
        if col in data:
            data[col] = _from_blob_json(data[col])

    if "passed" in data and data["passed"] is not None:
        data["passed"] = bool(data["passed"])

    return data
