"""TC-R01 / account backend: storage selection smoke."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.mark.unit
def test_rag_disabled_has_no_retrieval(tmp_path):
    settings = Settings(
        _env_file=None,
        deepseek_api_key="",
        rag_enabled=False,
        mongodb_uri="",
        owl_log_file=tmp_path / "app.log",
        owl_account_file=tmp_path / "accounts.json",
    )
    with TestClient(create_app(settings=settings)) as client:
        assert client.app.state.retrieval is None
        assert client.app.state.ingestion is None
        assert client.app.state.account_backend == "json"