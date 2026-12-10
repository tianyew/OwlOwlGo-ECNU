"""IT-FULL-01: register → assessment → preferences → plan accept (A+B+C)."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from tests.helpers import login, submit_quiz


@pytest.mark.integration
def test_full_journey_smoke(tmp_path):
    settings = Settings(_env_file=None, deepseek_api_key="")
    client = TestClient(create_app(tmp_path / "accounts.json", settings=settings))

    reg = client.post(
        "/api/v1/auth/register",
        json={"username": "journey_user", "password": "test-password-42", "display_name": "旅程"},
    )
    assert reg.status_code == 201, reg.text

    submit_quiz(client)
    assert client.get("/api/v1/learning/progress").status_code == 200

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
    prefs_v = prefs.json()["version"]
    diagnosis_id = client.get("/api/v1/learning/progress").json()["results"]["assessment"][
        "submission_id"
    ]

    plan = client.post(
        "/api/v1/learning/plans/proposals",
        json={
            "request_id": str(uuid4()),
            "topic_id": "travel",
            "diagnosis_id": diagnosis_id,
            "preferences_version": prefs_v,
            "base_plan_version": 0,
        },
    ).json()

    revision = client.get("/api/v1/learning/progress").json()["revision"]
    accepted = client.post(
        f"/api/v1/learning/plans/{plan['plan_id']}/accept",
        json={"request_id": str(uuid4()), "base_plan_version": 0, "revision": revision},
    )
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["progress"]["state"]["topic"] == "travel"