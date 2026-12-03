"""IT-FULL-02 / TC-A01~04: auth register, login, logout, 401."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.mark.integration
def test_auth_register_login_logout(tmp_path):
    settings = Settings(_env_file=None, deepseek_api_key="", owl_log_file=tmp_path / "app.log")
    client = TestClient(create_app(tmp_path / "accounts.json", settings=settings))

    assert client.get("/api/v1/auth/me").status_code == 401

    reg = client.post(
        "/api/v1/auth/register",
        json={"username": "alice_tc", "password": "test-password-42", "display_name": "Alice"},
    )
    assert reg.status_code == 201, reg.text
    assert set(reg.json()) == {"id", "username", "display_name"}

    assert client.get("/api/v1/auth/me").status_code == 200

    client.cookies.clear()
    login = client.post(
        "/api/v1/auth/login",
        json={"username": "alice_tc", "password": "test-password-42"},
    )
    assert login.status_code == 200, login.text

    client.post("/api/v1/auth/logout")
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/learning/progress").status_code == 401