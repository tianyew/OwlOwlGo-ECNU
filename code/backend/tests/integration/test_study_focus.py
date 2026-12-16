"""Learning priorities are derived from formal submissions, never from a draft or preview."""

import json
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.domain.content.catalog import CATALOG
from app.main import create_app
from tests.helpers import login, submission_body, submit_quiz
from tests.integration.test_lessons import (
    PATH,
    PLANS,
    accept_plan,
    generate,
    lesson_fixture,
    propose,
)
from tests.integration.test_pretest import application, correct_answers, save, submit

BASE = "/api/v1/learning"


def _start(client):
    login(client)
    pretest = client.post(BASE + "/pretest/current").json()
    draft = save(client, pretest, correct_answers(pretest)).json()
    progress = submit(client, draft).json()["progress"]
    assert progress["profile"]["baseline"]["reading_level"] == 4
    assert progress["profile"]["baseline"]["basic_correct"] == 2
    assert progress["profile"]["evidence_count"] == 0
    return accept_plan(client)


@pytest.mark.parametrize("database", ["local", "mongo"])
def test_reteach_next_unit_and_keep_saved_text(tmp_path, request, database, monkeypatch):
    app = (
        application(tmp_path)
        if database == "local"
        else create_app(settings=request.getfixturevalue("mongo_database")[1])
    )
    with TestClient(app) as client:
        plan_id = _start(client)
        model = Mock(return_value=json.dumps(lesson_fixture()))
        monkeypatch.setattr("app.services.lessons.DeepSeekClient.complete", model)
        original = generate(client, plan_id).json()
        assert original["status"] == "ready"
        assert model.call_args.args[1]["study_focus"]["review"] is None
        unit = "unit-travel-0"
        body = submission_body(client, unit, [0, 0])
        url = f"{BASE}/quizzes/{unit}/submissions"
        wrong = client.post(url, json=body).json()["progress"]["profile"]
        assert client.post(url, json=body).json()["progress"]["profile"] == wrong
        priority = wrong["directions"]["travel"]
        assert priority["remaining"] == 1 and priority["review"]["skill"] == "方位词"
        assert propose(client, "campus")["study_focus"]["review"] is None
        assert propose(client, "travel")["study_focus"]["review"] == priority["review"]
        assert generate(client, plan_id).json() == original
        assert model.call_count == 1

        second = CATALOG["topics"][0]["units"][1]
        sample = lesson_fixture()
        sample["unit_id"] = second["id"]
        sample["grammar"]["examples"][0]["text"] = second["example"]
        for row, word in zip(sample["vocabulary"], ["机场", "地铁", "换乘"], strict=True):
            row["word"] = word
        model.return_value = json.dumps(sample)
        next_path = PATH.replace("travel-0", "travel-1")
        saved = client.post(
            next_path + "/generate",
            json={
                "plan_id": plan_id,
                "request_id": str(uuid4()),
            },
        ).json()
        assert saved["status"] == "ready"
        payload = model.call_args.args[1]
        assert payload["study_focus"]["review"] == priority["review"]
        assert "银行在车站左边" not in json.dumps(payload, ensure_ascii=False)
        assert "correct_index" not in json.dumps(payload)
        right = submit_quiz(client, unit)["progress"]["profile"]
        assert right["evidence_count"] == wrong["evidence_count"] == 2
        assert right["directions"]["travel"]["corrected"] == 1
        assert right["directions"]["travel"]["review"] is None
        assert right["focus_areas"] == []
        assert client.get(next_path, params={"plan_id": plan_id}).json() == saved
        assert model.call_count == 2
        assert len(client.get(PLANS + "/library").json()) == 1


def test_posttest_summary_is_as_of_submission(tmp_path):
    with TestClient(application(tmp_path)) as client:
        _start(client)
        submit_quiz(client, "unit-travel-0", [0, 0])
        result = submit_quiz(client, "post-travel")
        path = BASE + "/submissions/" + result["result"]["submission_id"]
        summary = client.get(path).json()["summary"]
        assert summary == {
            "new_total": 9,
            "new_correct": 9,
            "missed_total": 1,
            "recovered": 1,
            "review": None,
        }
        assert result["progress"]["profile"]["directions"]["travel"]["remaining"] == 0
        submit_quiz(client, "unit-travel-1")
        assert client.get(path).json()["summary"] == summary
