from __future__ import annotations

from skill_topography.classifier import FailureClassifier, FailureMode


def test_classifier_tool_selection_error():
    c = FailureClassifier()
    outcome = {
        "result": "FAILURE",
        "error_type": "wrong tool selected",
        "skill_name": "browser-use",
        "task_type": "coding",
        "activation_trigger": "used browser",
        "considered_alternatives": [{"skill": "terminal", "confidence": "HIGH"}],
    }
    mode = c.classify(outcome)
    assert mode == FailureMode.TOOL_SELECTION_ERROR
    assert c.get_intervention_type(mode) == "adjust_tool_guidance"


def test_classifier_cascading_failure():
    c = FailureClassifier()
    outcome = {
        "result": "FAILURE",
        "error_type": "previous step failed and cascaded",
        "failure_step": 4,
        "skill_name": "complex-workflow",
    }
    assert c.classify(outcome) == FailureMode.CASCADING_FAILURE


def test_classifier_context_decay():
    c = FailureClassifier()
    outcome = {
        "result": "FAILURE",
        "duration_seconds": 700,
        "failure_step": 5,
        "error_type": "lost context near end",
    }
    assert c.classify(outcome) == FailureMode.CONTEXT_DECAY
