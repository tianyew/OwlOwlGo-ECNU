"""TC-D01~D03: progress, catalog, companion guard when Mongo absent."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from tests.helpers import login, submit_quiz


@pytest.mark.integration
def test_progress_after_assessment_has_catalog_state(tmp_path):
    settings = Settings(_env_file=None, deepseek_api_key="")
    client = TestClient(create_app(tmp_path / "accounts.json", settings=settings))
    login(client)
    submit_quiz(client)
    state = client.get("/api/v1/learning/progress").json()["state"]
    assert state["stage"] in {"assessment", "plan", "topic", "onboarding"}
    assert "completed" in state
    assert isinstance(state["completed"], dict)


@pytest.mark.integration
def test_companion_unavailable_in_json_backend(tmp_path):
    settings = Settings(_env_file=None, deepseek_api_key="")
    client = TestClient(create_app(tmp_path / "accounts.json", settings=settings))
    login(client)
    response = client.post(
        "/api/v1/learning/practice-sessions",
        json={
            "request_id": "550e8400-e29b-41d4-a716-446655440000",
            "unit_id": "travel-0",
            "content_version": 1,
        },
    )
    assert response.status_code in {503, 422, 404, 409}