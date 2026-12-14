"""Lesson generation, persistence, isolation and failure recovery through the public API."""

import json
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.db.repositories.lessons import LessonRepository
from app.domain.content.catalog import CATALOG
from app.domain.content.lessons import validate_lesson
from app.integrations.llm.deepseek import AnalysisUnavailable
from app.main import create_app
from tests.helpers import login, submit_quiz

PATH = "/api/v1/learning/lessons/travel-0"


def lesson_fixture():
    example = {
        "text": CATALOG["topics"][0]["units"][0]["example"],
        "pinyin": "Qǐngwèn, dìtiězhàn zài nǎr? Zài yínháng pángbiān.",
        "translation": "Excuse me, where is the metro station? Next to the bank.",
    }
    return {
        "unit_id": "travel-0",
        "overview": "根据前测，本课先辨认地点，再练习礼貌问路。",
        "vocabulary": [
            {"word": word, "pinyin": pinyin, "meaning": meaning}
            for word, pinyin, meaning in (
                ("车站", "chēzhàn", "station"),
                ("左边", "zuǒbian", "left"),
                ("附近", "fùjìn", "nearby"),
            )
        ],
        "grammar": {
            "explanation": "先用请问，再用在哪儿询问地点。",
            "examples": [example, {**example, "text": "请问，图书馆在哪儿？在学校旁边。"}],
        },
        "passage": {
            "text": (
                "今天我到一个新城市旅行。我先找车站，再向路人询问图书馆在哪儿。"
                "路人告诉我，图书馆在银行旁边。"
            ),
            "pinyin": "Jīntiān wǒ dào yí gè xīn chéngshì lǚxíng.",
            "translation": "Today I visit a new city and ask for directions.",
        },
        "dialogue": [
            {**example, "speaker": speaker, "text": text}
            for speaker, text in (
                ("游客", "请问，图书馆在哪儿？"),
                ("路人", "在银行右边。"),
                ("游客", "是在车站附近吗？"),
                ("路人", "是的，往前走就到了。"),
            )
        ],
        "exercises": [
            {
                "instruction": "用请问和在哪儿询问车站的位置。",
                "reference_answer": "请问，车站在哪儿？",
                "explanation": "先礼貌开头，再询问位置。",
            },
            {
                "instruction": "用右边介绍图书馆的位置。",
                "reference_answer": "图书馆在银行右边。",
                "explanation": "以银行为参照说明方位。",
            },
        ],
        "self_check": ["能用请问礼貌地询问地点。", "能用方位词说明两个地点的位置关系。"],
    }


def accept_plan(client):
    progress = client.get("/api/v1/learning/progress").json()
    if not (progress.get("pretest") or {}).get("completed"):
        submit_quiz(client)
    preferences = client.put(
        "/api/v1/learning/preferences",
        json={
            "version": 0,
            "goal": "独立去图书馆问路",
            "daily_minutes": 30,
            "self_reported_level": "beginner",
        },
    ).json()
    progress = client.get("/api/v1/learning/progress").json()
    diagnosis_id = (
        progress["pretest"]["id"]
        if progress.get("pretest")
        else progress["results"]["assessment"]["submission_id"]
    )
    plan = client.post(
        "/api/v1/learning/plans/proposals",
        json={
            "request_id": str(uuid4()),
            "topic_id": "travel",
            "diagnosis_id": diagnosis_id,
            "preferences_version": preferences["version"],
            "base_plan_version": 0,
        },
    ).json()
    accepted = client.post(
        f"/api/v1/learning/plans/{plan['plan_id']}/accept",
        json={
            "request_id": str(uuid4()),
            "base_plan_version": 0,
            "revision": progress["revision"],
        },
    )
    assert accepted.status_code == 200, accepted.text
    return plan["plan_id"]


@pytest.fixture
def prepared(tmp_path):
    app = create_app(tmp_path / "accounts.json", settings=Settings(_env_file=None))
    with TestClient(app) as client:
        login(client)
        yield client, app, accept_plan(client)


def generate(client, plan_id, request_id=None):
    return client.post(
        PATH + "/generate",
        json={
            "plan_id": plan_id,
            "request_id": request_id or str(uuid4()),
        },
    )


def test_generate_save_restore_and_idempotence(prepared, monkeypatch):
    client, app, plan_id = prepared
    model = Mock(return_value=json.dumps(lesson_fixture(), ensure_ascii=False))
    monkeypatch.setattr("app.services.lessons.DeepSeekClient.complete", model)
    before = client.get("/api/v1/learning/progress").json()
    assert client.get(PATH, params={"plan_id": plan_id}).json()["status"] == "missing"
    result = generate(client, plan_id)
    assert result.status_code == 200, result.text
    assert result.json()["status"] == "ready"
    assert result.json()["content"] == lesson_fixture()
    assert client.get(PATH, params={"plan_id": plan_id}).json() == result.json()
    assert generate(client, plan_id).json() == result.json()
    assert model.call_count == 1
    payload = model.call_args.args[1]
    assert payload["goal"] == "独立去图书馆问路"
    assert "user_id" not in json.dumps(payload)
    assert "quiz" not in payload["base_unit"]
    assert client.get("/api/v1/learning/progress").json() == before
    assert app.state.content_db.content_questions.count_documents({}) == 0


def test_failure_retry_only_on_new_explicit_request(prepared, monkeypatch):
    client, app, plan_id = prepared
    model = Mock(
        side_effect=[AnalysisUnavailable(), '{"unit_id":"wrong"}', json.dumps(lesson_fixture())]
    )
    monkeypatch.setattr("app.services.lessons.DeepSeekClient.complete", model)
    request_id = str(uuid4())
    first = generate(client, plan_id, request_id).json()
    assert first["status"] == "failed" and first["content"] is None
    assert generate(client, plan_id, request_id).json() == first
    assert model.call_count == 1
    assert generate(client, plan_id).json()["status"] == "failed"
    assert generate(client, plan_id).json()["status"] == "ready"
    assert app.state.content_db.generated_lessons.count_documents({}) == 1


def test_inflight_duplicate_and_expired_lease(prepared, monkeypatch):
    client, app, plan_id = prepared
    from app.services.lessons import context

    user = client.get("/api/v1/auth/me").json()["id"]
    key, source, _ = context(app, user, "travel-0", plan_id)
    row, token = app.state.lessons.claim(user, key, str(uuid4()), source)
    model = Mock()
    monkeypatch.setattr("app.services.lessons.DeepSeekClient.complete", model)
    assert generate(client, plan_id).status_code == 202
    model.assert_not_called()
    app.state.lessons.collection.update_one(
        {"_id": key},
        {
            "$set": {
                "lease_until": datetime.now(UTC) - timedelta(seconds=1),
            }
        },
    )
    assert client.get(PATH, params={"plan_id": plan_id}).json()["status"] == "failed"
    app.state.lessons.finish(user, key, token, {"status": "ready", "content": lesson_fixture()})
    assert app.state.lessons.get(user, key)["status"] == "failed"


def test_access_and_stale_output_are_rejected(prepared, monkeypatch):
    client, app, plan_id = prepared
    guest = TestClient(app)
    assert guest.get(PATH, params={"plan_id": plan_id}).status_code == 401
    guest.post(
        "/api/v1/auth/register",
        json={
            "username": "peer",
            "password": "test-password-42",
            "display_name": "Peer",
        },
    )
    assert guest.get(PATH, params={"plan_id": plan_id}).status_code == 404
    assert generate(guest, plan_id).status_code == 404
    assert (
        client.get(PATH.replace("travel-0", "campus-0"), params={"plan_id": plan_id}).status_code
        == 404
    )
    assert (
        client.post(
            PATH + "/generate",
            headers={"Origin": "https://evil.example"},
            json={"plan_id": plan_id, "request_id": str(uuid4())},
        ).status_code
        == 403
    )

    def late_output(*args, **kwargs):
        app.state.content_db.study_plans.update_one(
            {"_id": plan_id}, {"$set": {"status": "history"}}
        )
        return json.dumps(lesson_fixture())

    monkeypatch.setattr("app.services.lessons.DeepSeekClient.complete", late_output)
    assert generate(client, plan_id).status_code == 409
    assert app.state.lessons.collection.find_one()["status"] == "failed"


def test_reading_writing_pretest_evidence_reaches_generation(tmp_path, monkeypatch):
    app = create_app(tmp_path / "accounts.json", settings=Settings(_env_file=None))
    model = Mock(return_value=json.dumps(lesson_fixture()))
    monkeypatch.setattr("app.services.lessons.DeepSeekClient.complete", model)
    with TestClient(app) as client:
        login(client)
        attempt = client.post("/api/v1/learning/pretest/current").json()
        saved = client.put(
            f"/api/v1/learning/pretest/attempts/{attempt['id']}/draft",
            json={
                "revision": attempt["revision"],
                "current": 15,
                "answers": {question["id"]: None for question in attempt["questions"]},
            },
        )
        assert saved.status_code == 200, saved.text
        submitted = client.post(
            f"/api/v1/learning/pretest/attempts/{attempt['id']}/submit",
            json={
                "revision": saved.json()["revision"],
            },
        )
        assert submitted.status_code == 200, submitted.text
        plan_id = accept_plan(client)
        assert generate(client, plan_id).json()["status"] == "ready"
        evidence = model.call_args.args[1]["diagnosis"]["evidence"]
        assert evidence["reading"]["level"] == 0
        assert len(evidence["items"]) == 16


@pytest.mark.parametrize(
    "change", ["wrong_unit", "missing_core", "blank", "markup", "score", "vocabulary"]
)
def test_invalid_lesson_is_not_accepted(change):
    value = deepcopy(lesson_fixture())
    if change == "wrong_unit":
        value["unit_id"] = "campus-0"
    elif change == "missing_core":
        value["grammar"]["examples"][0]["text"] = "换掉原有句型。"
    elif change == "blank":
        value["passage"]["translation"] = "  "
    elif change == "markup":
        value["overview"] = "<script>alert(1)</script>"
    elif change == "score":
        value["score"] = 100
    else:
        for index, word in enumerate(value["vocabulary"]):
            word["word"] = f"无关词{index}"
    with pytest.raises(ValueError):
        validate_lesson(json.dumps(value), CATALOG["topics"][0]["units"][0])


def test_real_mongo_restart_keeps_generated_lesson(mongo_database, monkeypatch):
    db, settings = mongo_database
    model = Mock(return_value=json.dumps(lesson_fixture()))
    monkeypatch.setattr("app.services.lessons.DeepSeekClient.complete", model)
    with TestClient(create_app(settings=settings)) as client:
        login(client)
        plan_id = accept_plan(client)
        saved = generate(client, plan_id).json()
        assert saved["status"] == "ready"
    with TestClient(create_app(settings=settings)) as restarted:
        login(restarted)
        assert restarted.get(PATH, params={"plan_id": plan_id}).json() == saved
        assert generate(restarted, plan_id).json() == saved
    assert db.generated_lessons.count_documents({}) == 1
    assert model.call_count == 1
    assert LessonRepository(db).collection.name == "generated_lessons"


def test_real_mongo_only_one_concurrent_generator(mongo_database):
    db, _ = mongo_database
    repo = LessonRepository(db)
    key = "a" * 64
    source = {"plan_id": "test-plan", "unit_id": "travel-0"}
    with ThreadPoolExecutor(max_workers=4) as pool:
        claims = list(
            pool.map(lambda _: repo.claim("test-user", key, str(uuid4()), source), range(4))
        )
    assert sum(token is not None for _, token in claims) == 1
    assert all(row["status"] == "running" for row, _ in claims)
    assert db.generated_lessons.count_documents({}) == 1
