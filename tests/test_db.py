from __future__ import annotations

import sqlite3

from skill_topography.db import (
    close_db,
    get_db,
    get_recent_outcomes,
    init_db,
    record_activation,
    record_outcome,
    record_situation,
)


def test_db_schema_and_wal(tmp_path):
    db_path = tmp_path / "topography.db"
    close_db()
    conn = init_db(db_path)

    mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
    assert str(mode).lower() == "wal"

    tables = {
        r[0]
        for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    }
    expected = {
        "situations",
        "activations",
        "outcomes",
        "skill_versions",
        "probes",
        "interventions",
        "landscapes",
        "shadow_deployments",
    }
    assert expected.issubset(tables)


def test_record_and_retrieve_outcome(tmp_path):
    db_path = tmp_path / "topography.db"
    close_db()
    conn = init_db(db_path)

    sid = record_situation(
        conn,
        task_type="coding",
        tools_available=["terminal", "read_file"],
        context_occupancy=0.2,
        time_features={"hour": 10, "dow": 2},
        recent_history=["a", "b"],
        features_vector={"tool_count": 2},
    )
    aid = record_activation(
        conn,
        situation_id=sid,
        skill_name="test-skill",
        rank=1,
        activation_trigger="matched coding",
        confidence="HIGH",
        considered_alternatives=[{"skill": "other", "confidence": "MEDIUM"}],
        rejected_reasons={"other": "less precise"},
    )
    _oid = record_outcome(
        conn,
        activation_id=aid,
        result="FAILURE",
        failure_mode="TOOL_SELECTION_ERROR",
        failure_step=2,
        error_type="wrong tool",
        agent_self_report={"notes": "picked browser"},
        duration_seconds=12.5,
    )

    rows = get_recent_outcomes(conn, limit=10)
    assert len(rows) == 1
    row = rows[0]
    assert row["skill_name"] == "test-skill"
    assert row["failure_mode"] == "TOOL_SELECTION_ERROR"
    assert row["duration_seconds"] == 12.5
    assert row["tools_available"] == ["terminal", "read_file"]
