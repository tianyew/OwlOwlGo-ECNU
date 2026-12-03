"""TC-B03: pretest blueprint shape."""

import pytest

from app.domain.learner.pretest import BLUEPRINT


@pytest.mark.unit
def test_blueprint_has_reading_and_writing_items():
    assert len(BLUEPRINT["questions"]) >= 8
    kinds = {item["kind"] for item in BLUEPRINT["questions"]}
    assert "choice" in kinds
    assert "writing" in kinds or "open" in kinds


@pytest.mark.unit
def test_each_question_has_kind_and_id():
    allowed = {"choice", "fill", "writing", "open"}
    for item in BLUEPRINT["questions"]:
        assert item["id"]
        assert item["kind"] in allowed