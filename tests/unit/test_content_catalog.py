"""TC-D01: public catalog and quiz access."""

import pytest

from app.domain.content.catalog import get_quiz, public_catalog


@pytest.mark.unit
def test_public_catalog_lists_topics():
    catalog = public_catalog()
    topic_ids = {t["id"] for t in catalog["topics"]}
    assert topic_ids == {"travel", "daily", "campus", "poetry"}
    assert len(catalog["topics"]) == 4


@pytest.mark.unit
def test_get_quiz_assessment_exists():
    quiz = get_quiz("assessment")
    assert quiz["id"] == "assessment"
    assert len(quiz["questions"]) >= 1


@pytest.mark.unit
def test_get_quiz_unknown_raises():
    with pytest.raises(KeyError):
        get_quiz("not-a-quiz")