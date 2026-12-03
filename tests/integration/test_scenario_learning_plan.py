"""IT-SCN-01: scenario — pretest → preferences → plan proposal → accept."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from tests.helpers import login, submit_quiz


@pytest.mark.integration
def test_scenario_pretest_preferences_plan_accept(tmp_path):
    settings = Settings(_env_file=None, deepseek_api_key="")
    app = create_app(tmp_path / "accounts.json", settings=settings)
    client = TestClient(app)
    login(client)

    submit_quiz(client)

    prefs = client.put(
        "/api/v1/learning/preferences",
        json={
            "version": 0,
            "goal": "学会旅行问路",
            "self_reported_level": "beginner",
            "daily_minutes": 30,
        },
    )
    assert prefs.status_code == 200, prefs.text
    prefs_body = prefs.json()
    assert prefs_body["version"] == 1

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
            "preferences_version": prefs_body["version"],
            "base_plan_version": 0,
        },
    )
    assert proposal.status_code == 200, proposal.text
    plan = proposal.json()
    assert plan["status"] == "candidate"
    assert plan["days"][0]["total_minutes"] <= 30

    revision = client.get("/api/v1/learning/progress").json()["revision"]
    accepted = client.post(
        f"/api/v1/learning/plans/{plan['plan_id']}/accept",
        json={"request_id": str(uuid4()), "base_plan_version": 0, "revision": revision},
    )
    assert accepted.status_code == 200, accepted.text
    body = accepted.json()
    assert body["plan"]["status"] == "accepted"
    assert body["progress"]["state"]["topic"] == "travel"

    current = client.get("/api/v1/learning/plans/current").json()
    assert current["plan"]["plan_id"] == plan["plan_id"]