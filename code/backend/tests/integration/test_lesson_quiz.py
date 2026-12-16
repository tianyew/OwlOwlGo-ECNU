"""Lesson-scoped quiz generation, private snapshots and grading."""

import json
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.integrations.embedding.client import EmbeddingUnavailable
from app.integrations.llm.deepseek import AnalysisUnavailable
from app.main import create_app
from app.schemas.retrieval import RetrievalHit, RetrievalResult
from tests.helpers import login
from tests.integration.test_lessons import PATH, PROGRESS, accept_plan, generate, lesson_fixture

QUIZ = "/api/v1/learning/quizzes/unit-travel-0"
OPEN = QUIZ + "/lesson"
SUBMIT = QUIZ + "/submissions"


def paper():
    return {
        "questions": [
            {
                "prompt": "第一次问路，怎么礼貌地询问车站位置？",
                "options": ["请问，车站在哪儿？", "车站多少钱？", "请问，几点了？"],
                "answer": "请问，车站在哪儿？",
                "knowledge_point": "车站",
                "reference": 1,
                "explanation": "用请问开头并用在哪儿询问位置。",
                "difficulty": 1,
            },
            {
                "prompt": "书店在学校左边，站在学校门口要往哪边看？",
                "options": ["右边", "左边", "上面"],
                "answer": "左边",
                "knowledge_point": "左边",
                "reference": 1,
                "explanation": "题干已说明书店在学校的左边。",
                "difficulty": 1,
            },
        ]
    }


def configure(app, client, monkeypatch):
    model = Mock(return_value=json.dumps(lesson_fixture()))
    monkeypatch.setattr("app.services.lessons.DeepSeekClient.complete", model)
    login(client)
    plan = accept_plan(client)
    lesson_id = generate(client, plan).json()["lesson_id"]
    model.reset_mock()
    model.return_value = json.dumps(paper())
    hit = RetrievalHit(
        chunk_id="ref:1",
        document_id="hsk-task",
        title="HSK 一级",
        source="大纲",
        text="【HSK 1级｜任务｜PDF 第6页】\n询问地点",
        license="test",
        content_version=1,
        score=0.81,
    )
    app.state.retrieval = Mock()
    app.state.retrieval.search.return_value = RetrievalResult(hits=[hit], embedding_key="test")
    return model, plan, {"lesson_id": lesson_id}


@pytest.fixture
def setup(tmp_path, monkeypatch):
    app = create_app(tmp_path / "accounts.json", settings=Settings(_env_file=None))
    with TestClient(app) as client:
        yield client, app, *configure(app, client, monkeypatch)


def submission(client, quiz):
    return {
        "submission_id": str(uuid4()),
        "content_version": quiz["content_version"],
        "lesson_id": quiz["lesson_id"],
        "revision": client.get(PROGRESS).json()["revision"],
        "answers": [
            {"question_id": q["id"], "selected_index": q["options"].index(item["answer"])}
            for q, item in zip(quiz["questions"], paper()["questions"], strict=True)
        ],
    }


def exercise(client, app, model, body):
    res = client.post(OPEN, json=body)
    assert res.status_code == 200, res.text
    quiz = res.json()
    assert quiz["question_source"] == "rag_ai"
    assert all(set(q) == {"id", "category", "prompt", "options"} for q in quiz["questions"])
    assert client.post(OPEN, json=body).json() == quiz
    model.assert_called_once()
    evidence = model.call_args.args[1]
    assert evidence["passage"] == lesson_fixture()["passage"]["text"]
    assert evidence["references"]["1"].endswith("询问地点")
    assert evidence["objective"] and evidence["study_focus"] and "diagnosis" not in evidence
    assert app.state.retrieval.search.call_args.args[0].filters.difficulty == 1
    assert client.get(QUIZ).json()["question_source"] == "catalog"
    answers = submission(client, quiz)
    url = f"/api/v1/learning/quiz-attempts/{quiz['attempt_id']}/draft"
    assert (
        client.put(
            url, json={"current": 0, "answers": [{"question_id": "bad", "selected_index": 1}]}
        ).status_code
        == 422
    )
    draft = {"current": 0, "answers": answers["answers"][:1]}
    assert client.put(url, json=draft).status_code == 200
    assert client.post(OPEN, json=body).json()["draft"] == draft
    missed = submission(client, quiz)
    missed["answers"][0]["selected_index"] = (missed["answers"][0]["selected_index"] + 1) % 3
    first = client.post(SUBMIT, json=missed)
    assert first.status_code == 200, first.text
    result = first.json()["result"]
    assert result["score"] == 50
    assert result["items"][0]["reference"]["chunk_id"] == "ref:1"
    assert result["attempt_id"] == quiz["attempt_id"]
    mistake = client.get("/api/v1/learning/review-queue").json()["items"][0]
    assert mistake["unit_id"] == "travel-0"
    assert mistake["point"]["point_kind"] == "word"
    assert mistake["point"]["name"] == "车站"
    points = first.json()["progress"]["profile"]["knowledge_points"]
    assert any(p["name"] == "车站" and p["latest_score"] == 0 for p in points)
    saved = client.post(OPEN, json=body).json()
    assert saved["draft"] is None and saved["result"] == result
    answers = submission(client, quiz)
    graded = client.post(SUBMIT, json=answers)
    assert graded.status_code == 200, graded.text
    assert graded.json()["result"]["score"] == 100
    assert client.post(SUBMIT, json=answers).json()["result"] == graded.json()["result"]
    assert client.post(OPEN, json=body).json()["result"]["score"] == 100
    assert client.get("/api/v1/learning/review-queue").json()["items"] == []
    model.assert_called_once()


def test_lesson_quiz_roundtrip(setup):
    client, app, model, _, body = setup
    exercise(client, app, model, body)


def test_mongo_quiz_roundtrip(mongo_database, monkeypatch):
    _, settings = mongo_database
    app = create_app(settings=settings)
    with TestClient(app) as client:
        model, _, body = configure(app, client, monkeypatch)
        exercise(client, app, model, body)


@pytest.mark.parametrize(
    "bad",
    [
        {"answer": "不存在"},
        {"prompt": "请问，车站在哪儿？哪句话能正确问路？"},
        {"difficulty": 6},
        {"knowledge_point": "脱离课程"},
        {"reference": 99},
        {"options": ["车站", "车站！", "学校"]},
        {"answer": False},
    ],
)
def test_bad_question_falls_back_without_publishing(setup, bad):
    client, app, model, _, body = setup
    invalid = paper()
    invalid["questions"][0].update(bad)
    model.return_value = json.dumps(invalid)
    quiz = client.post(OPEN, json=body).json()
    assert quiz["question_source"] == "catalog"
    assert quiz["questions"][0]["prompt"] == client.get(QUIZ).json()["questions"][0]["prompt"]
    assert app.state.content_db.content_questions.count_documents({}) == 0
    assert client.post(OPEN, json=body).json() == quiz
    assert model.call_count == 2


def test_validation_retry_reuses_hits(setup):
    client, app, model, _, body = setup
    model.side_effect = ["{}", json.dumps(paper())]
    assert client.post(OPEN, json=body).json()["question_source"] == "rag_ai"
    assert model.call_count == 2
    assert app.state.retrieval.search.call_count == 2


def test_failed_services_and_version_isolation(setup):
    client, app, model, plan, first = setup
    original = client.post(OPEN, json=first).json()
    model.return_value = json.dumps(lesson_fixture())
    preview = client.post(
        PATH + "/generate",
        json={"plan_id": plan, "replace_lesson_id": first["lesson_id"], "request_id": str(uuid4())},
    ).json()
    second = {"lesson_id": preview["lesson_id"]}
    assert client.post(OPEN, json=second).status_code == 409
    selection = {"plan_id": plan, "version": 1, **second, "current_lesson_id": first["lesson_id"]}
    assert client.put(PATH + "/selection", json=selection).status_code == 200
    model.side_effect = AnalysisUnavailable()
    fallback = client.post(OPEN, json=second).json()
    assert fallback["attempt_id"] != original["attempt_id"]
    assert fallback["question_source"] == "catalog"
    assert client.post(SUBMIT, json=submission(client, original) | second).status_code == 422
    assert client.post(OPEN, json=first).status_code == 409
    selection.update(**first, current_lesson_id=second["lesson_id"])
    assert client.put(PATH + "/selection", json=selection).status_code == 200
    assert client.post(OPEN, json=first).json() == original
    peer = TestClient(app)
    assert peer.post(OPEN, json=first).status_code == 401
    assert (
        peer.post(
            "/api/v1/auth/register",
            json={
                "username": "peer",
                "password": "test-password-42",
                "display_name": "Peer",
            },
        ).status_code
        == 201
    )
    assert peer.post(OPEN, json=first).status_code == 404


def test_no_rag_no_model(setup):
    client, app, model, _, body = setup
    app.state.retrieval.search.side_effect = EmbeddingUnavailable()
    assert client.post(OPEN, json=body).json()["question_source"] == "catalog"
    model.assert_not_called()
