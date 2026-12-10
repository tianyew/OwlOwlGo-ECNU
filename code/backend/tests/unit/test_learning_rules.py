import pytest
from pydantic import ValidationError

from app.domain.content.catalog import get_quiz, grade, validate_quiz_answers
from app.domain.learner.profile import latest_wrong, statistics
from app.schemas.unit_quiz import UnitAnswer


@pytest.mark.parametrize("index", [0, 1, 3])
def test_valid_choice_index(index):
    assert UnitAnswer(question_id="q", selected_index=index).selected_index == index


@pytest.mark.parametrize("index", [-1, 4, "1", True, 1.5])
def test_invalid_choice_index(index):
    with pytest.raises(ValidationError):
        UnitAnswer(question_id="q", selected_index=index)


def test_choice_must_exist_on_that_question():
    questions = [{"id": "q", "options": ["甲", "乙", "丙"]}]
    validate_quiz_answers(questions, {"q": 2})
    with pytest.raises(ValueError):
        validate_quiz_answers(questions, {"q": 3})


@pytest.mark.parametrize(("correct", "passed"), [(5, False), (6, True), (7, True)])
def test_posttest_score_boundary(correct, passed):
    quiz = get_quiz("post-travel")
    answers = {
        q["id"]: q["answer"] if i < correct else (q["answer"] + 1) % len(q["options"])
        for i, q in enumerate(quiz["questions"])
    }
    result = grade(quiz["id"], answers)
    assert (result["score"], result["passed"]) == (correct * 10, passed)


@pytest.mark.parametrize("answers", [{}, {"outside": 0}])
def test_reject_incomplete_or_foreign_answers(answers):
    with pytest.raises(ValueError):
        grade("post-travel", answers)


@pytest.mark.parametrize(("count", "status"), [
    (0, "unmeasured"), (1, "insufficient"), (2, "emerging"),
    (4, "emerging"), (5, "stable"),
])
def test_profile_evidence_boundaries(count, status):
    result = statistics([{"source_question_id": str(i), "is_correct": True} for i in range(count)])
    assert result["evidence_status"] == status
    assert result["score"] == (100 if count else None)


def test_retry_preserves_first_evidence():
    result = statistics([
        {"source_question_id": "q", "is_correct": False},
        {"source_question_id": "q", "is_correct": True},
    ])
    assert (result["evidence_count"], result["repeat_count"]) == (1, 1)
    assert (result["score"], result["latest_score"]) == (0, 100)


def test_targeted_review_prioritizes_weaker_cell():
    def item(source, bloom, correct=False):
        return {"source_question_id": source, "bloom": bloom, "dimension": "reading",
                "is_correct": correct}

    def submission(key, items):
        return {"submission_id": key, "kind": "posttest", "created_at": key,
                "topic": "travel", "quiz_id": "post-travel", "items": items}

    records = {
        "1": submission("1", [item("a", "apply"), item("b", "apply")]),
        "2": submission("2", [item("c", "understand"), item("d", "understand", True)]),
    }
    recent = latest_wrong(records, {})
    targeted = latest_wrong(records, {}, targeted=True)
    assert recent["items"][0]["source_question_id"] == "c"
    assert [item["source_question_id"] for item in targeted["items"]] == ["a", "b", "c"]
    assert "0 / 2" in targeted["items"][0]["reason"]
