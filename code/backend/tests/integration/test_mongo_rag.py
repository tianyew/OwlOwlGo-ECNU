"""Real mongot coverage, deliberately never substituted with mongomock."""

import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

import pytest
from pymongo import MongoClient

from app.db.repositories.knowledge import DocumentConflict
from app.db.repositories.mongo_knowledge import MongoKnowledgeRepository
from app.db.schema import initialize_schema
from app.db.vector_index import KnowledgeStorageUnavailable, initialize_vector_index
from app.schemas.retrieval import RetrievalFilters, RetrievalQuery
from app.services.retrieval import IngestionService, RetrievalService
from tests.integration.test_rag import FakeEmbedder, doc
from tests.integration.test_rag import rag_db as rag_db


@pytest.fixture(scope="module")
def vector_database(pytestconfig):
    uri = os.environ.get("OWL_TEST_VECTOR_URI")
    if not uri:
        if pytestconfig.getoption("--vector"):
            pytest.fail("--vector requires OWL_TEST_VECTOR_URI")
        pytest.skip("Set OWL_TEST_VECTOR_URI for real MongoDB Vector Search tests")
    client = MongoClient(uri, tz_aware=True, serverSelectionTimeoutMS=5000)
    name = "test_vector_" + uuid4().hex
    try:
        db = client[name]
        initialize_schema(db)
        initialize_vector_index(db, "test_vectors", 2)
        yield db
    finally:
        client.drop_database(name)
        client.close()


@pytest.fixture
def repo(vector_database):
    vector_database.rag_documents.delete_many({})
    vector_database.rag_chunks.delete_many({})
    return MongoKnowledgeRepository(vector_database, "test_vectors", 2, 30)


def test_vector_filters_scores_versions_and_delete(repo):
    ingestion, service = (
        IngestionService(repo, FakeEmbedder()),
        RetrievalService(repo, FakeEmbedder()),
    )
    ids = ingestion.ingest(doc())
    assert ingestion.ingest(doc()) == ids
    ingestion.ingest(doc("travel", text="旅游练习", direction_ids=["travel"]))
    for name, changes in [
        ("draft", {"review_status": "draft"}),
        ("internal", {"visibility": "internal"}),
        ("answer", {"answer_visibility": "answer"}),
    ]:
        ingestion.ingest(doc(name, **changes))
    hits = service.search(RetrievalQuery(query="声调", min_score=0.5)).hits
    assert [h.document_id for h in hits] == ["tone"]
    assert hits[0].score == pytest.approx(1)
    assert not service.search(RetrievalQuery(query="声调", filters={"language": "en"})).hits
    assert not service.search(
        RetrievalQuery(query="声调", filters={"direction_id": "unknown"})
    ).hits
    with pytest.raises(DocumentConflict):
        ingestion.ingest(doc(text="声调改写"))
    ingestion.ingest(doc(text="声调新版", content_version=2))
    hits = service.search(RetrievalQuery(query="声调", min_score=0.5)).hits
    assert len(hits) == 1 and hits[0].content_version == 2
    # Feed stale search results back after delete: authoritative checks must suppress them.
    stale = repo._query([1, 0], {"document_id": "tone"}, 10)
    assert ingestion.delete("tone")
    with patch.object(repo, "_query", return_value=stale):
        assert service.search(RetrievalQuery(query="声调")).hits == []
    assert not ingestion.delete("tone")


def test_unindexed_generation_failure_preserves_old_version(repo):
    ingestion = IngestionService(repo, FakeEmbedder())
    ingestion.ingest(doc())
    with patch.object(repo, "_wait_generation", side_effect=KnowledgeStorageUnavailable("pending")):
        with pytest.raises(KnowledgeStorageUnavailable):
            ingestion.ingest(doc(text="声调新版", content_version=2))
    hits = repo.search([1, 0], FakeEmbedder.key, RetrievalFilters(), 4)
    assert len(hits) == 1 and hits[0].content_version == 1
    assert repo.search([1, 0], "different-model", RetrievalFilters(), 4) == []


def test_concurrent_publish_conflict_and_revoke_during_indexing(repo):
    ingestion = IngestionService(repo, FakeEmbedder())
    ingestion.ingest(doc())
    wait = repo._wait_generation
    barrier = Barrier(2)

    def synchronize(*args):
        wait(*args)
        barrier.wait(timeout=30)

    def publish(label):
        try:
            ingestion.ingest(doc(text="声调" + label, content_version=2))
            return "published"
        except DocumentConflict:
            return "conflict"

    with patch.object(repo, "_wait_generation", side_effect=synchronize):
        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sorted(pool.map(publish, ["A", "B"])) == ["conflict", "published"]

    def revoke(*args):
        wait(*args)
        repo.delete("tone")

    with patch.object(repo, "_wait_generation", side_effect=revoke):
        with pytest.raises(DocumentConflict):
            ingestion.ingest(doc(text="声调再次发布", content_version=3))
    assert repo.search([1, 0], FakeEmbedder.key, RetrievalFilters(), 4) == []


def test_cosine_score_mapping_and_and_filters(repo):
    for name, vector in [("same", [1, 0]), ("orthogonal", [0, 1]), ("opposite", [-1, 0])]:
        repo.replace(doc(name, difficulty=2), name, "vectors", ["source"], [vector])
    hits = repo.search(
        [1, 0],
        "vectors",
        RetrievalFilters(
            direction_id="daily", knowledge_point_id="tone", difficulty=2, language="zh"
        ),
        10,
    )
    assert [h.document_id for h in hits] == ["same", "orthogonal", "opposite"]
    assert [h.score for h in hits] == pytest.approx([1, 0, -1], abs=1e-6)
    assert repo.search([1, 0], "vectors", RetrievalFilters(difficulty=3), 4) == []


def test_authenticated_http_ingest_search_and_restart(vector_database, tmp_path):
    from uuid import UUID

    from fastapi.testclient import TestClient

    from app.core.config import Settings
    from app.main import create_app
    from tests.helpers import login

    settings = Settings(
        _env_file=None,
        owl_account_backend="mongodb",
        rag_enabled=True,
        mongodb_uri=os.environ["OWL_TEST_VECTOR_URI"],
        mongodb_database=vector_database.name,
        rag_vector_index="test_vectors",
        rag_embedding_dimensions=2,
        owl_log_file=tmp_path / "app.log",
        owl_learning_file=tmp_path / "learning.json",
    )
    with patch("app.main.CompatibleEmbedder", return_value=FakeEmbedder()):
        with TestClient(create_app(settings=settings)) as client:
            login(client)
            user = UUID(client.get("/api/v1/auth/me").json()["id"])
            payload = doc("http-document").model_dump()
            assert client.post("/api/v1/knowledge/documents", json=payload).status_code == 403
            settings.rag_ingest_user_ids = [user]
            assert client.post("/api/v1/knowledge/documents", json=payload).status_code == 200
            result = client.post(
                "/api/v1/knowledge/search",
                json={
                    "query": "声调",
                    "filters": {"document_id": "http-document"},
                },
            )
            assert result.status_code == 200
            assert result.json()["hits"][0]["document_id"] == "http-document"
        with TestClient(create_app(settings=settings)) as client:
            login(client)
            assert client.post(
                "/api/v1/knowledge/search",
                json={
                    "query": "声调",
                    "filters": {"document_id": "http-document"},
                },
            ).json()["hits"][0]["score"] == pytest.approx(1)
            with patch.object(
                client.app.state.retrieval.repository,
                "_query",
                side_effect=KnowledgeStorageUnavailable("unavailable"),
            ):
                assert (
                    client.post("/api/v1/knowledge/search", json={"query": "声调"}).status_code
                    == 503
                )
    assert not settings.owl_learning_file.exists()


def test_postgres_vector_import_preserves_data_and_rejects_conflicts(rag_db, repo):
    from app.db.data_migration import import_knowledge
    from app.db.repositories.knowledge import PostgresKnowledgeRepository

    db = repo.db
    legacy = PostgresKnowledgeRepository(rag_db)
    IngestionService(legacy, FakeEmbedder()).ingest(doc("migration-source"))
    target = repo
    assert import_knowledge(rag_db, target, dry_run=True)["documents"] == 1
    assert db.rag_documents.count_documents({}) == 0
    assert import_knowledge(rag_db, target)["chunks"] == 1
    assert import_knowledge(rag_db, target)["chunks"] == 1
    query = RetrievalQuery(query="声调")
    old = RetrievalService(legacy, FakeEmbedder()).search(query)
    new = RetrievalService(target, FakeEmbedder()).search(query)
    assert new == old
    IngestionService(target, FakeEmbedder()).ingest(
        doc("migration-source", text="声调新版本", content_version=2),
    )
    with pytest.raises(ValueError, match="target conflict"):
        import_knowledge(rag_db, target)
    assert RetrievalService(legacy, FakeEmbedder()).search(query) == old
