"""Storage selection must be explicit and database errors never choose a file."""

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from pymongo.errors import ServerSelectionTimeoutError

from app.core.config import Settings
from app.db.repositories.mongo_accounts import MongoAccountRepository
from app.main import create_app


def test_mongo_does_not_construct_postgres_when_rag_is_disabled(tmp_path):
    settings = Settings(
        _env_file=None, owl_account_backend="mongodb",
        mongodb_uri="mongodb://127.0.0.1:1", database_url="not-a-postgres-url",
        owl_log_file=tmp_path / "app.log",
    )
    with patch("app.main.mongo_client") as client:
        app = create_app(settings=settings)
        assert isinstance(app.state.accounts, MongoAccountRepository)
        assert app.state.account_backend == "mongodb"
        with patch("app.main.check_mongo_schema", side_effect=ServerSelectionTimeoutError()):
            with pytest.raises(ServerSelectionTimeoutError):
                with TestClient(app):
                    pass
        client.return_value.close.assert_called_once()
    assert not (tmp_path / "accounts.json").exists()


def test_explicit_mongo_requires_uri_and_does_not_fall_back(tmp_path):
    settings = Settings(
        _env_file=None, owl_account_backend="mongodb", mongodb_uri="",
        owl_log_file=tmp_path / "app.log",
    )
    with pytest.raises(ValueError, match="MONGODB_URI"):
        create_app(settings=settings)


def test_file_fixture_overrides_mongo_and_auto_prefers_mongo(tmp_path):
    settings = Settings(
        _env_file=None, owl_account_backend="auto", mongodb_uri="mongodb://127.0.0.1:1",
        database_url="invalid-unused-url", owl_log_file=tmp_path / "app.log",
    )
    with patch("app.main.mongo_client"):
        assert create_app(settings=settings).state.account_backend == "mongodb"
    with patch("app.main.mongo_client") as client:
        assert create_app(tmp_path / "accounts.json", settings).state.account_backend == "json"
        client.assert_not_called()


def test_postgres_account_backend_is_rejected():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, owl_account_backend="postgres")


def test_database_url_does_not_select_postgres_accounts(tmp_path):
    settings = Settings(
        _env_file=None, mongodb_uri="", database_url="invalid-unused-url",
        owl_account_file=tmp_path / "accounts.json", owl_log_file=tmp_path / "app.log",
    )
    with patch("app.main.database_engine") as engine:
        with TestClient(create_app(settings=settings)) as client:
            assert client.get("/api/v1/auth/me").status_code == 401
            assert client.app.state.account_backend == "json"
        engine.assert_not_called()
