"""TC-B01~02: assessment quiz after login."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from tests.helpers import login, submit_quiz


@pytest.mark.integration
def test_assessment_requires_login(tmp_path):
    settings = Settings(_env_file=None, deepseek_api_key="")
    client = TestClient(create_app(tmp_path / "accounts.json", settings=settings))
    assert client.get("/api/v1/learning/progress").status_code == 401


@pytest.mark.integration
def test_assessment_submission_updates_progress(tmp_path):
    settings = Settings(_env_file=None, deepseek_api_key="")
    client = TestClient(create_app(tmp_path / "accounts.json", settings=settings))
    login(client)
    submit_quiz(client)
    progress = client.get("/api/v1/learning/progress").json()
    assert progress["results"]["assessment"]["submission_id"]