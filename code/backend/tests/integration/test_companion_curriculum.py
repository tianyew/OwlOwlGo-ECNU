"""Every catalog unit has its own assistant practice, model context and fallback."""

from copy import deepcopy

import pytest

from app.domain.content.catalog import CATALOG, CONTENT_VERSION, QUIZZES
from app.domain.intervention.content import CurriculumPracticeContent
from app.integrations.llm.companion import GenerationUnavailable
from app.services.companion import validate_feedback
from tests.integration.test_companion import ROOT, event, start
from tests.integration.test_companion import assistant as assistant
from tests.integration.test_companion_rag import connect

UNITS = [(topic["id"], unit) for topic in CATALOG["topics"] for unit in topic["units"]]


@pytest.mark.parametrize("topic_id,unit", UNITS, ids=[u["id"] for _, u in UNITS])
def test_each_unit_opens_teaches_and_restores_its_own_context(assistant, topic_id, unit):
    client, app, _, model, user, retrieval = connect(assistant)
    before = deepcopy(app.state.learning.get(user))
    response = start(client, unit_id=unit["id"])
    assert response.status_code == 200, response.text
    session = response.json()
    assert session["unit_id"] == unit["id"] and session["lesson"]["title"] == unit["title"]
    assert all(q["id"].startswith("assistant-") for q in session["questions"])
    assert not any(key in q for q in session["questions"] for key in (
        "answer", "explanation", "hints", "teaching_example", "scenario_task",
    ))
    response = event(client, session, "chat", message="请讲讲本课重点")
    assert response.status_code == 200, response.text
    assert model.calls[-1]["unit_id"] == unit["id"]
    assert model.calls[-1]["lesson"]["goal"] == unit["goal"]
    query = retrieval.search.call_args.args[0]
    assert query.filters.direction_id == topic_id
    assert unit["title"] in query.query
    assert client.get(ROOT + "/practice-sessions/current", params={
        "unit_id": unit["id"],
    }).json()["session"]["session_id"] == session["session_id"]
    assert len(model.calls) == 1
    assert app.state.learning.get(user) == before


@pytest.mark.parametrize("topic_id,unit", UNITS, ids=[u["id"] for _, u in UNITS])
def test_each_unit_fallbacks_are_valid_and_separate_from_formal_bank(topic_id, unit):
    content = CurriculumPracticeContent()
    lesson = content.lesson(unit["id"], CONTENT_VERSION)
    formal = {q["id"] for quiz in QUIZZES.values() for q in quiz["questions"]}
    for question in lesson["questions"]:
        assert question["id"] not in formal
        for action, level in (("hint", 2), ("hint", 3), ("explain", 4),
                              ("example", 0), ("scenario", 0)):
            feedback = content.fallback(question, action, level)
            assert validate_feedback(feedback, question, action, level)
            if unit["id"] != "travel-0":
                assert feedback["template_version"] == "assistant-curriculum-v1"
                if action == "example":
                    assert feedback["explanation"] == unit["grammar"]
                elif action == "scenario":
                    assert unit["title"] in feedback["scene"]


def test_switching_units_isolates_history_and_formal_guard_covers_all_units(assistant):
    client, _, _, model, _ = assistant
    first = event(client, start(client).json(), "explain").json()["session"]
    second = start(client, unit_id="poetry-4").json()
    response = event(client, second, "chat", message="讲讲怎样分享读诗的感受")
    assert response.status_code == 200
    assert model.calls[-1]["context"]["recent_dialogue"] == []
    assert second["session_id"] != first["session_id"]
    assert "reference" not in model.calls[-1]
    client.post(ROOT + "/pretest/current")
    calls = len(model.calls)
    for _, unit in UNITS:
        assert start(client, unit_id=unit["id"]).status_code == 409
    assert len(model.calls) == calls


def test_new_unit_provider_failure_uses_its_own_example(assistant):
    client, _, _, model, _ = assistant

    def unavailable(*args):
        raise GenerationUnavailable("timeout")

    model.complete = unavailable
    session = start(client, unit_id="poetry-3").json()
    response = event(client, session, "example")
    assert response.status_code == 200
    assert response.json()["feedback"]["source"] == "template"
    assert "小鸟" in response.json()["feedback"]["text"]
    assert "洗手间" not in response.json()["feedback"]["text"]
