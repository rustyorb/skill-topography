from __future__ import annotations

from skill_topography.db import close_db, init_db, record_activation, record_situation
from skill_topography.landscape import FeatureExtractor, LandscapeEngine


def test_feature_extractor_basic():
    fx = FeatureExtractor()
    out = fx.extract(
        {
            "task_type": "coding",
            "tools_available": ["terminal", "web_search", "read_file"],
            "context_occupancy": 0.45,
            "time_features": {"hour": 11, "dow": 2},
            "recent_history": ["a", "b"],
        }
    )
    assert out["tool_count"] == 3.0
    assert out["has_terminal"] == 1.0
    assert out["has_web"] == 1.0
    assert out["task_type:coding"] == 1.0


def test_compute_landscape(tmp_path):
    close_db()
    conn = init_db(tmp_path / "topography.db")

    # positive examples for skill-a
    for _ in range(4):
        sid = record_situation(
            conn,
            task_type="coding",
            tools_available=["terminal", "read_file"],
            context_occupancy=0.2,
            time_features={"hour": 10, "dow": 2},
            recent_history=[],
            features_vector={"x": 1},
        )
        record_activation(conn, situation_id=sid, skill_name="skill-a", rank=1, confidence="HIGH")

    # negative examples (other skill)
    for _ in range(4):
        sid = record_situation(
            conn,
            task_type="research",
            tools_available=["web_search"],
            context_occupancy=0.3,
            time_features={"hour": 16, "dow": 4},
            recent_history=[],
            features_vector={"x": 0},
        )
        record_activation(conn, situation_id=sid, skill_name="skill-b", rank=1, confidence="MEDIUM")

    engine = LandscapeEngine(conn)
    land = engine.compute_landscape("skill-a")
    assert land["skill_name"] == "skill-a"
    assert land["sample_count"] == 8
    assert isinstance(land["attractor_features"], list)
    assert isinstance(land["gradient_data"], dict)


def test_detect_conflicts():
    engine = LandscapeEngine(init_db())
    conflict = engine.detect_conflicts(
        {
            "skill_name": "a",
            "attractor_features": [
                {"feature": "task_type:coding", "correlation": 0.7},
                {"feature": "has_terminal", "correlation": 0.6},
            ],
        },
        {
            "skill_name": "b",
            "attractor_features": [
                {"feature": "task_type:coding", "correlation": 0.68},
                {"feature": "has_terminal", "correlation": 0.59},
            ],
        },
    )
    assert conflict is not None
    assert conflict["severity"] in {"low", "medium", "high"}
