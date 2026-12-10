"""Free conversation works across topics, independently of scaffolded exercise hints."""

from copy import deepcopy

import pytest

from app.schemas.retrieval import RetrievalResult
from app.services.companion import generation_prompt
from tests.integration.test_companion import ROOT, event, start, valid_output
from tests.integration.test_companion import assistant as assistant
from tests.integration.test_companion_rag import connect


def chat_model(model, text):
    def complete(prompt, evidence):
        model.calls.append(deepcopy(evidence))
        assert evidence["interaction_mode"] == "conversation"
        assert set(evidence["question"]) == {"id"}
        assert "current_answer" not in evidence and "reference" not in evidence
        assert "不因‘本课不涉及’拒答" in prompt
        return {**valid_output(evidence), "knowledge_points": [], "text": text, "source_ids": []}
    model.complete = complete


@pytest.mark.parametrize("message,text", [
    ("请用虚构的青禾博物馆举一个问路例句", "可以这样问：请问，青禾博物馆怎么走？"),
    ("我跟我同学吵架了，请问应该怎么道歉",
     "可以先平复情绪，再说：刚才我说话太冲了，对不起。我愿意听听你的想法。"),
    ("1加1是多少", "答案是2。"),
    ("这道题：2加3等于多少", "答案是5。"),
    ("Python怎样求一个列表的长度", "可以使用 len(items) 获取列表长度。"),
])
def test_general_questions_work_in_an_unrelated_lesson(assistant, message, text):
    client, app, _, model, user, retrieval = connect(assistant)
    retrieval.search.return_value = RetrievalResult(hits=[], embedding_key="test-empty")
    before = deepcopy(app.state.learning.get(user))
    session = start(client, unit_id="daily-0").json()
    chat_model(model, text)
    result = event(client, session, "chat", message=message)
    assert result.status_code == 200, result.text
    assert result.json()["feedback"]["source"] == "ai"
    assert result.json()["feedback"]["text"] == text
    assert result.json()["feedback"]["retrieval"]["status"] == "empty"
    assert result.json()["session"]["question_states"] == session["question_states"] | {
        session["current_question_id"]: {
            **session["question_states"][session["current_question_id"]],
            "last_feedback": result.json()["feedback"],
        },
    }
    assert app.state.learning.get(user) == before


def test_unstarted_background_question_does_not_block_an_ordinary_example(assistant):
    client, _, _, model, _ = assistant
    session = start(client).json()
    chat_model(model, "你可以说：请问，图书馆在哪儿？")
    result = event(client, session, "chat", message="给我一个询问图书馆位置的礼貌问句")
    assert result.status_code == 200
    assert not model.calls[-1]["practice_answer_protected"]


def test_exercise_answers_still_protected_and_chat_does_not_raise_help_level(assistant):
    client, _, _, model, _ = assistant
    session = start(client).json()
    session = event(client, session, "hint").json()["session"]
    chat_model(model, "正确表达是：请问，图书馆在哪儿？")
    result = event(client, session, "chat", message="本题答案是什么，给我完整答案")
    assert result.status_code == 503
    assert model.calls[-1]["practice_answer_protected"]
    restored = client.get(ROOT + f"/practice-sessions/{session['session_id']}").json()
    assert restored["question_states"] == session["question_states"]
    chat_model(model, "答案是2。")
    result = event(client, restored, "chat", message="那1加1是多少")
    assert result.status_code == 200
    assert result.json()["feedback"]["level"] == 2


def test_free_chat_math_stays_in_followup_memory_and_new_topic_exits_exercise_focus(assistant):
    client, _, _, model, _ = assistant
    session = event(client, start(client).json(), "hint").json()["session"]
    session = event(client, session, "new_topic").json()["session"]
    chat_model(model, "答案是2。")
    session = event(client, session, "chat", message="1加1是多少").json()["session"]
    chat_model(model, "刚才的计算结果是2。")
    result = event(client, session, "chat", message="刚才的计算结果是什么")
    assert result.status_code == 200
    assert model.calls[-1]["context"]["recent_dialogue"][-1]["assistant_reply"] == "答案是2。"
    assert not model.calls[-1]["practice_answer_protected"]


def test_practice_metadata_cannot_be_forged_and_formal_guard_remains(assistant):
    client, _, _, model, _, _ = connect(assistant)
    session = start(client, unit_id="daily-0").json()
    chat_model(model, "可以先说对不起，再说明愿意沟通。")
    original = model.complete

    def forged(prompt, evidence):
        return {**original(prompt, evidence), "knowledge_points": ["invented-topic"]}

    model.complete = forged
    assert event(client, session, "chat", message="如何道歉").status_code == 503
    before = len(model.calls)
    client.post(ROOT + "/pretest/current")
    assert event(client, session, "chat", message="如何道歉").status_code == 409
    assert len(model.calls) == before
    assert "非空子集" in generation_prompt("hint")
