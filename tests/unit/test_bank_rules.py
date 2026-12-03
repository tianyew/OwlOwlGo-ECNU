"""TC-011~012 and blueprint matching for question bank rules."""

import pytest

from app.domain.content.bank_rules import matches_blueprint, publishable, split_ids


@pytest.mark.unit
def test_publishable_valid_choice():
    doc = {
        "prompt": "题干",
        "explanation": "解析",
        "syllabus_reference": "依据",
        "question_type": "single_choice",
        "options": ["A", "B"],
        "answer": 0,
    }
    assert publishable(doc) is True


@pytest.mark.unit
def test_publishable_rejects_missing_explanation():
    doc = {
        "prompt": "题干",
        "explanation": "",
        "syllabus_reference": "依据",
        "question_type": "single_choice",
        "options": ["A", "B"],
        "answer": 0,
    }
    assert publishable(doc) is False


@pytest.mark.unit
def test_split_ids_handles_commas_and_lists():
    assert split_ids("travel,food") == ["travel", "food"]
    assert split_ids(["a", " b "]) == ["a", "b"]


@pytest.mark.unit
def test_matches_blueprint_requires_published_approved():
    doc = {
        "published": False,
        "review_status": "approved",
        "question_type": "single_choice",
        "options": ["A", "B"],
        "answer": 0,
        "topic_ids": ["travel"],
        "unit_ids": ["travel-0"],
        "allowed_uses": ["unit"],
    }
    assert matches_blueprint(doc, {"topic": "travel", "unit_id": "travel-0"}) is False
    doc["published"] = True
    assert matches_blueprint(doc, {"topic": "travel", "unit_id": "travel-0"}) is True