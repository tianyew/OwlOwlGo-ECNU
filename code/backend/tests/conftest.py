"""Database integration tests always own their isolated schema/database."""

import os
from uuid import uuid4

import pytest

from app.core.config import Settings
from app.db.mongo import mongo_client
from app.db.schema import initialize_schema


def pytest_addoption(parser):
    parser.addoption(
        "--vector", action="store_true", help="Require real MongoDB Vector Search tests",
    )
    parser.addoption(
        "--postgres", action="store_true",
        help="Run RAG tests using DATABASE_URL from backend/.env (isolated schemas)",
    )
    parser.addoption(
        "--mongo", action="store_true",
        help="Require real MongoDB tests; uses dedicated OWL_TEST_MONGODB_URI only",
    )


@pytest.fixture
def mongo_database(tmp_path, pytestconfig):
    uri = os.environ.get("OWL_TEST_MONGODB_URI")
    if not uri:
        if pytestconfig.getoption("--mongo"):
            pytest.fail("--mongo requires dedicated OWL_TEST_MONGODB_URI")
        pytest.skip("Set OWL_TEST_MONGODB_URI to run real MongoDB replica set tests")
    name = f"test_auth_{uuid4().hex}"
    settings = Settings(
        _env_file=None, owl_account_backend="mongodb", mongodb_uri=uri,
        mongodb_database=name, database_url="", deepseek_api_key="",
        owl_learning_file=tmp_path / "learning.json", owl_log_file=tmp_path / "app.log",
        owl_seed_demo_account=False,
    )
    client = mongo_client(settings)
    try:
        initialize_schema(client[name])
        yield client[name], settings
    finally:
        # Never derive a cleanup target from a user-supplied database name or URI path.
        client.drop_database(name)
        client.close()

