from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from tests.helpers import login, submit_quiz


def setup_client(tmp_path):
    settings = Settings(_env_file=None, deepseek_api_key="")
    app = create_app(tmp_path / "accounts.json", settings=settings)
    client = TestClient(app)
    login(client)
    return client, app


def save_preferences(client, minutes=30, version=0, goal="学会旅行问路"):
    response = client.put(
        "/api/v1/learning/preferences",
        json={
            "version": version,
            "goal": goal,
            "self_reported_level": "beginner",
            "daily_minutes": minutes,
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_preferences_boundaries_and_conflict(tmp_path):
    client, _app = setup_client(tmp_path)
    empty = client.get("/api/v1/learning/preferences").json()
    assert empty == {
        "version": 0,
        "goal": "",
        "self_reported_level": "unknown",
        "daily_minutes": None,
    }
    for invalid in (9, 121, 10.5, None, "30"):
        payload = {
            "version": 0,
            "goal": "学会旅行问路",
            "self_reported_level": "beginner",
            "daily_minutes": invalid,
        }
        assert client.put("/api/v1/learning/preferences", json=payload).status_code == 422
    assert client.put(
        "/api/v1/learning/preferences",
        json={"version": 0, "goal": "   ", "self_reported_level": "beginner", "daily_minutes": 30},
    ).status_code == 422
    first = save_preferences(client, 30, 0)
    assert first["version"] == 1
    assert client.put(
        "/api/v1/learning/preferences",
        json={
            "version": 0,
            "goal": "另一窗口",
            "self_reported_level": "basic",
            "daily_minutes": 40,
        },
    ).status_code == 409
    other = TestClient(_app)
    other.post(
        "/api/v1/auth/register",
        json={"username": "peer", "display_name": "Peer", "password": "test-password"},
    )
    assert other.get("/api/v1/learning/preferences").json()["daily_minutes"] is None


def test_plan_proposal_accept_and_replay(tmp_path):
    client, _app = setup_client(tmp_path)
    submit_quiz(client)
    prefs = save_preferences(client, 30, 0)
    diagnosis_id = client.get("/api/v1/learning/progress").json()["results"]["assessment"][
        "submission_id"
    ]
    request_id = str(uuid4())
    proposal = client.post(
        "/api/v1/learning/plans/proposals",
        json={
            "request_id": request_id,
            "topic_id": "travel",
            "diagnosis_id": diagnosis_id,
            "preferences_version": prefs["version"],
            "base_plan_version": 0,
        },
    )
    assert proposal.status_code == 200, proposal.text
    plan = proposal.json()
    assert plan["status"] == "candidate"
    assert plan["days"][0]["total_minutes"] <= 30
    assert client.get("/api/v1/learning/progress").json()["state"]["topic"] is None
    replay = client.post(
        "/api/v1/learning/plans/proposals",
        json={
            "request_id": request_id,
            "topic_id": "travel",
            "diagnosis_id": diagnosis_id,
            "preferences_version": prefs["version"],
            "base_plan_version": 0,
        },
    )
    assert replay.json()["plan_id"] == plan["plan_id"]
    explanation = client.post(
        f"/api/v1/learning/plans/{plan['plan_id']}/explanation",
        json={"request_id": str(uuid4())},
    )
    assert explanation.status_code == 200
    assert explanation.json()["source"] == "rule"
    revision = client.get("/api/v1/learning/progress").json()["revision"]
    accept_id = str(uuid4())
    accepted = client.post(
        f"/api/v1/learning/plans/{plan['plan_id']}/accept",
        json={"request_id": accept_id, "base_plan_version": 0, "revision": revision},
    )
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["plan"]["status"] == "accepted"
    assert accepted.json()["progress"]["state"]["topic"] == "travel"
    again = client.post(
        f"/api/v1/learning/plans/{plan['plan_id']}/accept",
        json={"request_id": accept_id, "base_plan_version": 0, "revision": revision},
    )
    assert again.json()["plan"]["version"] == accepted.json()["plan"]["version"]
    current = client.get("/api/v1/learning/plans/current").json()
    assert current["plan"]["plan_id"] == plan["plan_id"]
    later = client.get("/api/v1/learning/preferences").json()
    tiny = save_preferences(client, 10, later["version"])
    too_small = client.post(
        "/api/v1/learning/plans/proposals",
        json={
            "request_id": str(uuid4()),
            "topic_id": "travel",
            "diagnosis_id": diagnosis_id,
            "preferences_version": tiny["version"],
            "base_plan_version": current["plan"]["version"],
        },
    )
    assert too_small.status_code == 422
    assert too_small.json()["code"] == "budget_too_small"


def test_stale_candidate_is_rejected(tmp_path):
    client, _app = setup_client(tmp_path)
    submit_quiz(client)
    prefs = save_preferences(client, 30, 0)
    diagnosis_id = client.get("/api/v1/learning/progress").json()["results"]["assessment"][
        "submission_id"
    ]
    plan = client.post(
        "/api/v1/learning/plans/proposals",
        json={
            "request_id": str(uuid4()),
            "topic_id": "travel",
            "diagnosis_id": diagnosis_id,
            "preferences_version": prefs["version"],
            "base_plan_version": 0,
        },
    ).json()
    save_preferences(client, 40, prefs["version"])
    revision = client.get("/api/v1/learning/progress").json()["revision"]
    rejected = client.post(
        f"/api/v1/learning/plans/{plan['plan_id']}/accept",
        json={"request_id": str(uuid4()), "base_plan_version": 0, "revision": revision},
    )
    assert rejected.status_code == 409
    assert client.get("/api/v1/learning/plans/current").json()["plan"] is None


def submit_reading_pretest(client):
    from tests.integration.test_pretest import correct_answers, save, submit

    attempt = client.post("/api/v1/learning/pretest/current").json()
    answers = correct_answers(attempt)
    saved = save(client, attempt, answers, len(attempt["questions"]) - 1).json()
    result = submit(client, saved)
    assert result.status_code == 200, result.text
    return result.json()["attempt"]


def test_reading_pretest_unlocks_planning(tmp_path):
    client, _app = setup_client(tmp_path)
    attempt = submit_reading_pretest(client)
    prefs = save_preferences(client, 30, 0)
    proposal = client.post(
        "/api/v1/learning/plans/proposals",
        json={
            "request_id": str(uuid4()),
            "topic_id": "travel",
            "diagnosis_id": attempt["id"],
            "preferences_version": prefs["version"],
            "base_plan_version": 0,
        },
    )
    assert proposal.status_code == 200, proposal.text
    assert proposal.json()["status"] == "candidate"
    assert client.get("/api/v1/learning/progress").json()["state"]["topic"] is None
    plan_id = proposal.json()["plan_id"]
    explanation = client.post(
        f"/api/v1/learning/plans/{plan_id}/explanation", json={"request_id": str(uuid4())}
    ).json()
    assert explanation["source"] == "rule"
    assert "阅读达到四级参考任务" in explanation["summary"]
    total = attempt["result"]["writing"]["basic_total"]
    assert f"基础书写 {total} 题答对 {total} 题" in explanation["summary"]
    assert explanation["unit_reasons"][0]["evidence_ids"] == [attempt["id"]]
