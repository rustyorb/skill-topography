from __future__ import annotations

from pathlib import Path

from skill_topography.db import close_db, get_recent_outcomes, init_db
from skill_topography.telemetry import SituationCapture, TelemetryBatch


def test_capture_from_session(tmp_path):
    session_dir = tmp_path / "sessions" / "s1"
    session_dir.mkdir(parents=True)
    (session_dir / "transcript.md").write_text(
        """
        user: implement feature
        tool call functions.terminal
        skill_view(name='github-auth')
        [SKILL_TOPOGRAPHY_REPORT]
        skill_used: github-auth
        outcome: FAILURE
        failure_mode: TOOL_SELECTION_ERROR
        selection_confidence: HIGH
        considered_alternatives: repo-management, code-review
        [/SKILL_TOPOGRAPHY_REPORT]
        """
    )

    captured = SituationCapture().capture_from_session(session_dir)
    assert captured["task_type"] == "coding"
    assert "terminal" in captured["tools_available"]
    assert captured["reports"][0]["skill_used"] == "github-auth"


def test_batch_processing(tmp_path, monkeypatch):
    sessions_dir = tmp_path / "sessions"
    sessions_dir.mkdir(parents=True)

    session_dir = sessions_dir / "s2"
    session_dir.mkdir()
    (session_dir / "transcript.md").write_text(
        """
        [SKILL_TOPOGRAPHY_REPORT]
        skill_used: cron-designer
        outcome: PARTIAL_SUCCESS
        failure_mode: CONTENT_MISALIGNED
        selection_confidence: MEDIUM
        [/SKILL_TOPOGRAPHY_REPORT]
        """
    )

    # isolate runtime state
    scan_path = tmp_path / "last_scan.json"
    monkeypatch.setattr("skill_topography.telemetry.LAST_SCAN_PATH", scan_path)

    close_db()
    init_db(tmp_path / "topography.db")

    batch = TelemetryBatch(sessions_dir=sessions_dir)
    summary = batch.process_batch()

    assert summary["sessions_found"] == 1
    assert summary["sessions_processed"] == 1
    assert summary["total_situations"] == 1
    assert summary["total_activations"] == 1
    assert summary["total_outcomes"] == 1

    rows = get_recent_outcomes(batch.conn, limit=10)
    assert len(rows) == 1
    assert rows[0]["skill_name"] == "cron-designer"
