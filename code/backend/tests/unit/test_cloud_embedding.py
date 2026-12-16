"""Cloud migration, with no live API or application database."""
import json
import re
from unittest.mock import Mock

import httpx
import mongomock
import pytest

from app.core.config import BACKEND_ROOT, Settings
from app.db.repositories import mongo_knowledge as mongo
from app.integrations.embedding.client import CompatibleEmbedder, EmbeddingUnavailable


def test_backend_template_covers_each_setting_once():
    template = BACKEND_ROOT / ".env.example"
    keys = re.findall(r"^(?:# )?([A-Z_0-9]+)=", template.read_text("utf-8"), re.M)
    assert sorted(keys) == sorted(field.upper() for field in Settings.model_fields)


def test_cloud_request_and_docker_routing():
    url = "https://dashscope.aliyuncs.com/compatible-mode/v1"

    def respond(request):
        assert str(request.url) == url + "/embeddings"
        assert request.headers["authorization"] == "Bearer test-key"
        assert json.loads(request.content) == {
            "model": "text-embedding-v4", "input": ["图书馆"],
            "dimensions": 1024, "encoding_format": "float",
        }
        return httpx.Response(200, json={"data": [{"index": 0, "embedding": [1.0] * 1024}]})

    settings = Settings(
        _env_file=None, rag_embedding_base_url=url, rag_embedding_api_key="test-key",
        rag_ollama_docker_base_url="http://host.docker.internal:11434/v1",
    )
    client = CompatibleEmbedder(settings, transport=httpx.MockTransport(respond))
    assert len(client.embed(["图书馆"])[0]) == 1024


@pytest.mark.parametrize("key", ["", "ollama"])
def test_cloud_requires_its_own_key(key):
    settings = Settings(
        _env_file=None, rag_embedding_api_key=key, deepseek_api_key="unrelated",
        rag_embedding_base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
    )
    transport = Mock()
    with pytest.raises(EmbeddingUnavailable, match="RAG_EMBEDDING_API_KEY"):
        CompatibleEmbedder(settings, transport=transport).embed(["图书馆"])
    transport.assert_not_called()


def test_preflight_interruption_resume_and_public_only(monkeypatch):
    db = mongomock.MongoClient().test
    repo = mongo.MongoKnowledgeRepository(db, "target", 2)
    monkeypatch.setattr(mongo, "check_vector_index", Mock())
    monkeypatch.setattr(repo, "_wait_generation", Mock())
    publish = Mock(side_effect=lambda db, callback: callback(None))
    monkeypatch.setattr(mongo, "transaction", publish)
    for name in ("a", "b", "deleted", "private", "answer", "draft"):
        spec = {
            "review_status": "draft" if name == "draft" else "approved",
            "visibility": "internal" if name == "private" else "public",
            "answer_visibility": "answer" if name == "answer" else "teaching",
        }
        doc = {"_id": name, "generation": name, "revision": 1, "deleted": name == "deleted",
               "embedding_key": "old", "spec": spec}
        db.rag_documents.insert_one(doc)
        for generation in (name, name + "-obsolete"):
            db.rag_chunks.insert_one({
                "document_id": name, "ordinal": 0, "generation": generation,
                "spec": spec, "embedding_key": "old", "embedding": [0, 1],
                "text": generation, "chunk_id": name + ":v1:0",
            })

    api = Mock(key="new")
    assert repo.reembed_public(api) == {"apply": False, "documents": 2, "chunks": 2}
    api.embed.assert_not_called()
    api.embed.side_effect = [[[1, 0]], EmbeddingUnavailable(), [[1, 0]]]
    with pytest.raises(EmbeddingUnavailable):
        repo.reembed_public(api, apply=True)
    publish.assert_not_called()
    assert db.rag_documents.count_documents({"embedding_key": "old"}) == 6
    assert repo.reembed_public(api, apply=True)["chunks"] == 2
    assert [c.args[0] for c in api.embed.call_args_list] == [["a"], ["b"], ["b"]]
    assert repo.reembed_public(api, apply=True)["documents"] == 0
    assert db.rag_documents.count_documents({"embedding_key": "new"}) == 2
    assert db.rag_chunks.count_documents({"embedding_key": "old"}) == 12
    publish.assert_called_once()
