import json
from copy import deepcopy
from unittest.mock import Mock

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.domain.learner.pretest import BLUEPRINT
from app.main import create_app
from tests.helpers import choose_topic, login, submit_quiz

PATH = "/api/v1/learning/pretest"
REFERENCE = {item["id"]: item for item in BLUEPRINT["questions"]}


def application(tmp_path):
    settings = Settings(_env_file=None, deepseek_api_key="", owl_log_file=tmp_path / "app.log")
    return create_app(tmp_path / "accounts.json", settings)


def correct_answers(attempt):
    answers = {}
    for public in attempt["questions"]:
        item = REFERENCE[public["id"]]
        if public["kind"] == "choice":
            answers[item["id"]] = public["options"].index(item["options"][item["answer"]])
        elif public["kind"] == "fill":
            answers[item["id"]] = item["accepted"][0]
        else:
            answers[item["id"]] = item["sample"]
    return answers


def save(client, attempt, answers, current=0):
    return client.put(
        f"{PATH}/attempts/{attempt['id']}/draft",
        json={"revision": attempt["revision"], "current": current, "answers": answers},
    )


def submit(client, attempt):
    return client.post(
        f"{PATH}/attempts/{attempt['id']}/submit", json={"revision": attempt["revision"]}
    )


def test_resume_submit_and_keep_immutable_personal_history(tmp_path, monkeypatch):
    app = application(tmp_path)
    with TestClient(app) as client:
        assert client.get(f"{PATH}/current").status_code == 401
        login(client)
        initial = client.get(f"{PATH}/current").json()
        assert initial["attempt"] is None
        assert initial["progress"]["revision"] == 0
        attempt = client.post(f"{PATH}/current").json()
        assert len(attempt["questions"]) == 16
        assert client.post(f"{PATH}/current").json() == attempt
        assert not any(
            {"answer", "accepted", "criteria", "sample", "explanation"} & question.keys()
            for question in attempt["questions"]
        )
        assert submit(client, attempt).status_code == 422
        answers = correct_answers(attempt)
        first_id = attempt["questions"][0]["id"]
        partial = save(client, attempt, {first_id: answers[first_id]}, 1).json()
        assert save(client, attempt, {first_id: answers[first_id]}, 1).json() == partial
        assert save(client, attempt, {first_id: None}, 2).status_code == 409
        assert save(client, partial, {"unrelated": 0}).status_code == 422
        assert save(client, partial, {first_id: True}).status_code == 422
        assert save(client, partial, {first_id: 3}).status_code == 422

    with TestClient(application(tmp_path)) as restored:
        login(restored)
        assert restored.get(f"{PATH}/current").json()["attempt"] == partial
        full = save(restored, partial, answers, 15).json()
        first = submit(restored, full)
        assert first.status_code == 200, first.text
        payload = first.json()
        result = payload["attempt"]["result"]
        assert result["reading"]["level"] == 4
        assert result["writing"] == {"basic_correct": 2, "basic_total": 2, "open_submitted": 2}
        assert result["feedback"] is None
        assert payload["progress"]["pretest"]["completed"]
        current = restored.get(f"{PATH}/current").json()
        assert current["attempt"]["result"] == result
        assert current["progress"] == payload["progress"]
        assert submit(restored, full).json() == payload
        assert save(restored, full, answers).status_code == 409
        report = f"{PATH}/history/{full['id']}"
        assert restored.post(f"{report}/feedback").status_code == 503
        assert restored.get(report).json()["result"] == result
        choose_topic(restored)
        submit_quiz(restored, "unit-travel-0")
        revision = restored.get("/api/v1/learning/progress").json()["revision"]
        reset = restored.post("/api/v1/learning/assessment/reset", json={"revision": revision})
        assert reset.status_code == 200, reset.text
        assert reset.json()["pretest"] is None
        assert reset.json()["state"]["completed"]["travel"] == [0]
        assert restored.post(f"{report}/feedback").status_code == 409
        assert restored.get(report).json()["result"] == result
        assert [entry["id"] for entry in restored.get(f"{PATH}/history").json()] == [full["id"]]
        changed_bank = deepcopy(BLUEPRINT)
        changed_bank["version"] = "fixture-version-2"
        changed_bank["questions"] = changed_bank["questions"][:-1]
        monkeypatch.setattr("app.domain.learner.pretest.BLUEPRINT", changed_bank)
        fresh = restored.post(f"{PATH}/current").json()
        assert fresh["id"] != full["id"]
        assert fresh["version"] == changed_bank["version"]
        assert len(fresh["questions"]) == 15
        assert restored.get(report).json()["result"] == result

    with TestClient(application(tmp_path)) as stranger:
        registration = stranger.post(
            "/api/v1/auth/register",
            json={"username": "someone_else", "password": "test-password-43", "display_name": "乙"},
        )
        assert registration.status_code == 201
        assert stranger.get(f"{PATH}/history").json() == []
        assert stranger.get(report).status_code == 404
        assert save(stranger, fresh, {}).status_code == 404


def test_independent_reading_bands_and_grounded_writing_feedback(tmp_path):
    app = application(tmp_path)
    with TestClient(app) as client:
        login(client)
        attempt = client.post(f"{PATH}/current").json()
        answers = correct_answers(attempt)
        answers["rw-r2-1"] = None
        answers["rw-r2-2"] = None
        answers["rw-w4-1"] = None
        ready = save(client, attempt, answers, 15).json()
        result = submit(client, ready).json()["attempt"]["result"]
        assert result["reading"]["level"] == 1
        assert result["reading"]["bands"][2]["correct"] == 3
        assert result["writing"]["open_submitted"] == 1
        report = f"{PATH}/history/{ready['id']}"

        reply = {
            "items": [
                {
                    "question_id": "rw-w3-1",
                    "checks": [
                        {"criterion_id": "criterion-2", "met": True, "quote": "图书馆"},
                        {"criterion_id": "criterion-1", "met": True, "quote": "星期六下午"},
                        {"criterion_id": "criterion-3", "met": True, "quote": "我们在图书馆见吧。"},
                    ],
                    "suggestion": "可以加一句询问同学是否方便。",
                }
            ]
        }
        invalid = deepcopy(reply)
        invalid["items"][0]["checks"][1]["quote"] = "星期日"
        duplicate = deepcopy(reply)
        duplicate["items"][0]["checks"][1]["criterion_id"] = "criterion-2"
        model = Mock(side_effect=[json.dumps(duplicate), json.dumps(invalid), json.dumps(reply)])
        app.state.writing_feedback.client.complete = model
        assert client.post(f"{report}/feedback").status_code == 503
        assert client.post(f"{report}/feedback").status_code == 503
        assert client.get(report).json()["result"]["feedback"] is None
        feedback = client.post(f"{report}/feedback").json()["feedback"]
        assert feedback["items"] == reply["items"]
        assert client.post(f"{report}/feedback").json()["feedback"] == feedback
        assert model.call_count == 3
        assert "user_id" not in model.call_args.args[1]
        assert model.call_args.args[1]["answers"]["rw-w3-1"]["criteria"]["criterion-2"] == (
            "交代一起学习的地点"
        )


def test_legacy_draft_gets_english_prompts_with_saved_answers_and_order(tmp_path, monkeypatch):
    app = application(tmp_path)
    old_blueprint = deepcopy(BLUEPRINT)
    for question in old_blueprint["questions"]:
        question.pop("prompt_en")
    with TestClient(app) as client:
        login(client)
        with monkeypatch.context() as legacy:
            legacy.setattr("app.domain.learner.pretest.BLUEPRINT", old_blueprint)
            attempt = client.post(f"{PATH}/current").json()
            draft = save(client, attempt, correct_answers(attempt), 15).json()
            assert all("prompt_en" not in question for question in draft["questions"])
        restored = client.get(f"{PATH}/current").json()["attempt"]
        assert restored["id"] == draft["id"]
        assert restored["answers"] == draft["answers"]
        assert restored["current"] == 15
        assert restored["revision"] == draft["revision"]
        for original, displayed in zip(draft["questions"], restored["questions"], strict=True):
            assert displayed == {**original, "prompt_en": REFERENCE[original["id"]]["prompt_en"]}
        report = submit(client, restored).json()["attempt"]["result"]
        assert report["items"][0]["prompt_en"] == "Where is the Chinese class?"
        assert report["reading"]["level"] == 4
