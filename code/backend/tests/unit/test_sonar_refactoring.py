"""Behavioral contracts for feedback validation and legacy migration."""

from copy import deepcopy

import pytest

from app.db.repositories.learning import JsonLearningRepository
from app.schemas.learning import LearningState
from app.services.companion import validate_feedback

QUESTION = {
    "id": "q1", "knowledge_points": ["方位"],
    "options": ["在左边", "多少钱"], "answer": 0, "explanation": "询问地点",
}


def feedback(**changes):
    return {
        "question_id": "q1", "level": 1, "knowledge_points": ["方位"],
        "text": " 先观察位置。 ", "example": "问路", "explanation": "比较表达",
        "roles": [" 游客 ", "接待员"], "scene": "街道", "task": "礼貌提问", **changes,
    }


@pytest.mark.parametrize(
    ("changes", "action", "error"),
    [
        ({"level": True}, "hint", "Invalid binding"),
        ({"question_id": "other"}, "hint", "Invalid binding"),
        ({"knowledge_points": []}, "hint", "Invalid knowledge"),
        ({"knowledge_points": ["unknown"]}, "hint", "Invalid knowledge"),
        ({"roles": [1]}, "scenario", "Invalid scenario"),
        ({"roles": ["x"] * 7}, "scenario", "Invalid scenario"),
        ({"example": " "}, "example", "Missing/oversized"),
        ({"text": "x" * 2501}, "hint", "Missing/oversized"),
        ({"text": "x" * 2100, "example": "y" * 2100, "explanation": "z" * 2100},
         "example", "Oversized content"),
        ({"text": "答案是Ａ"}, "hint", "Answer leakage"),
        ({"roles": ["在左边"]}, "scenario", "Answer leakage"),
    ],
)
def test_feedback_rejects_invalid_or_leaking_content(changes, action, error):
    with pytest.raises(ValueError, match=error):
        validate_feedback(feedback(**changes), QUESTION, action, 1)


def test_feedback_preserves_action_format_and_level_four_explanation():
    assert validate_feedback(feedback(), QUESTION, "scenario", 1) == (
        "先观察位置。\n街道\n礼貌提问\n角色： 游客 、接待员"
    )
    assert validate_feedback(feedback(), QUESTION, "example", 1) == (
        "先观察位置。\n问路\n比较表达"
    )
    assert validate_feedback(feedback(level=4, text="在左边"), QUESTION, "hint", 4) == "在左边"


@pytest.mark.parametrize("current", [True, -1, 99])
def test_migration_ignores_invalid_draft_cursor_and_is_idempotent(current):
    state = LearningState().model_dump()
    state["quiz"].update(stage="quiz", current=current, selected=0, answers=[])
    record = {"state": state}
    JsonLearningRepository.migrate(record)
    assert not record["state"].get("drafts")
    assert record["submissions"] == {}
    first = deepcopy(record)
    JsonLearningRepository.migrate(record)
    assert record == first
