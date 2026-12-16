"""Local models bypass shell proxies; hosted providers still honor them."""

import json
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from unittest.mock import Mock

import httpx
import pytest

from app.core.config import Settings
from app.integrations.embedding.client import (
    CompatibleEmbedder,
    EmbeddingUnavailable,
    local_endpoint,
)
from app.services import knowledge_cli


@contextmanager
def embedding_server():
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            requests.append(self.path)
            self.rfile.read(int(self.headers.get("Content-Length", 0)))
            payload = json.dumps({"data": [{"index": 0, "embedding": [1.0, 0.0]}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=lambda: server.serve_forever(poll_interval=0.01), daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", requests
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def configure_proxy(monkeypatch, address):
    for name in (
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "ALL_PROXY",
        "http_proxy",
        "https_proxy",
        "all_proxy",
    ):
        monkeypatch.setenv(name, address)
    for name in ("NO_PROXY", "no_proxy"):
        monkeypatch.setenv(name, "")


def settings(base_url):
    return Settings(
        _env_file=None,
        rag_embedding_base_url=base_url,
        rag_embedding_api_key="test-key",
        rag_embedding_model="local-test",
        rag_embedding_dimensions=2,
        rag_embedding_timeout=2,
    )


def test_docker_routes_local_ollama_without_changing_embedding_key():
    local = settings("http://127.0.0.1:11434/v1")
    docker_url = "http://host.docker.internal:11434/v1"
    docker = local.model_copy(update={"rag_ollama_docker_base_url": docker_url})
    assert local.rag_embedding_request_url == local.rag_embedding_base_url
    assert local_endpoint(docker.rag_embedding_request_url)

    def respond(request):
        assert str(request.url) == docker_url + "/embeddings"
        return httpx.Response(200, json={"data": [{"index": 0, "embedding": [1.0, 0.0]}]})

    client = CompatibleEmbedder(docker, transport=httpx.MockTransport(respond))
    assert client.key == CompatibleEmbedder(local).key
    assert client.embed(["你好"]) == [[1, 0]]


def test_docker_keeps_remote_embedding_provider():
    remote = settings("https://embedding.example.invalid/v1")
    remote.rag_ollama_docker_base_url = "http://host.docker.internal:11434/v1"
    assert remote.rag_embedding_request_url == remote.rag_embedding_base_url
    assert not local_endpoint(remote.rag_embedding_request_url)


def test_local_model_works_even_when_shell_proxy_is_broken(monkeypatch):
    configure_proxy(monkeypatch, "http://127.0.0.1:1")
    with embedding_server() as (base, requests):
        # Reproduce the old default-client failure before exercising the fix.
        with httpx.Client(timeout=1) as client:
            with pytest.raises(httpx.ConnectError):
                client.post(base + "/v1/embeddings", json={})
        assert CompatibleEmbedder(settings(base + "/v1")).embed(["你好"]) == [[1, 0]]
        assert requests == ["/v1/embeddings"]


def test_remote_endpoint_still_uses_configured_proxy(monkeypatch):
    with embedding_server() as (proxy, requests):
        configure_proxy(monkeypatch, proxy)
        endpoint = "http://embedding.example.invalid/v1"
        assert CompatibleEmbedder(settings(endpoint)).embed(["你好"]) == [[1, 0]]
        assert requests == [endpoint + "/embeddings"]


@pytest.mark.parametrize("status", [401, 403, 404, 429, 500])
def test_status_errors_explain_failure_without_provider_body(status):
    transport = httpx.MockTransport(
        lambda _request: httpx.Response(
            status,
            json={"error": {"message": "private-key-and-upstream-details"}},
        )
    )
    with pytest.raises(EmbeddingUnavailable) as error:
        CompatibleEmbedder(settings("https://example.test/v1"), transport=transport).embed(["你好"])
    assert str(status) in str(error.value)
    assert "private-key" not in str(error.value)
    assert "test-key" not in str(error.value)


def test_cli_embedding_check_does_not_need_database(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["knowledge_cli", "embedding-check"])
    monkeypatch.setattr(knowledge_cli, "Settings", lambda: settings("http://localhost:11434/v1"))
    model = Mock()
    model.embed.return_value = [[1, 0]]
    monkeypatch.setattr(knowledge_cli, "CompatibleEmbedder", lambda _: model)
    database = Mock()
    monkeypatch.setattr(knowledge_cli, "mongo_client", database)
    knowledge_cli.main()
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "ready" and result["dimensions"] == 2
    assert result["loopback_proxy_bypassed"] is True
    database.assert_not_called()


def test_cli_embedding_check_reports_actionable_error(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["knowledge_cli", "embedding-check"])
    monkeypatch.setattr(knowledge_cli, "Settings", lambda: settings("http://localhost:11434/v1"))
    model = Mock()
    model.embed.side_effect = EmbeddingUnavailable("无法连接向量服务。", reason="connection_failed")
    monkeypatch.setattr(knowledge_cli, "CompatibleEmbedder", lambda _: model)
    with pytest.raises(SystemExit) as error:
        knowledge_cli.main()
    assert error.value.code == 1
    stderr = capsys.readouterr().err
    assert "connection_failed" in stderr and "无法连接" in stderr
    assert "migration conflict" not in stderr
