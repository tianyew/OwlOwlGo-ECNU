"""TC-E01: learner profile from formal submissions."""

import pytest

from app.domain.learner.profile import build_profile, formal_records


@pytest.mark.unit
def test_formal_records_empty():
    assert formal_records({}) == []


@pytest.mark.unit
def test_build_profile_has_matrix_after_formal_submission():
    submissions = {
        "s1": {
            "submission_id": "s1",
            "quiz_id": "assessment",
            "kind": "assessment",
            "content_version": 1,
            "created_at": "2026-01-01T00:00:00+00:00",
            "items": [
                {
                    "source_question_id": "q1",
                    "dimension": "phonetics",
                    "bloom": "remember",
                    "category": "声调",
                    "is_correct": True,
                },
                {
                    "source_question_id": "q2",
                    "dimension": "phonetics",
                    "bloom": "understand",
                    "category": "拼音",
                    "is_correct": False,
                },
            ],
        }
    }
    profile = build_profile(submissions)
    assert profile["policy_version"] == "first-evidence-v1"
    assert len(profile["matrix"]) == 7
    assert profile["submission_count"] == 1