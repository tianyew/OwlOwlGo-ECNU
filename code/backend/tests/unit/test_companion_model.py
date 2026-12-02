"""Provider protocol and secret-safe failures, without any real credentials."""

import httpx
import pytest

from app.core.config import Settings
from app.integrations.llm.companion import CompanionModel, GenerationUnavailable


def settings(**changes):
    return Settings(
        _env_file=None,
        companion_base_url="https://model.example/v1",
        companion_model="example-model",
        companion_api_key="synthetic-test-secret",
        **changes,
    )


def test_compatible_payload_and_no_automatic_retry(monkeypatch):
    calls = []

    def handle(request):
        import json

        calls.append(request)
        assert str(request.url) == "https://model.example/v1/chat/completions"
        payload = json.loads(request.content)
        assert payload["model"] == "example-model" and not payload["stream"]
        assert "thinking" not in payload
        assert "synthetic-test-secret" not in request.content.decode()
        return httpx.Response(
            200,
            json={
                "choices": [{"finish_reason": "stop", "message": {"content": '{"text":"测试"}'}}]
            },
        )

    client = httpx.Client
    monkeypatch.setattr(
        httpx,
        "Client",
        lambda **kwargs: client(
            **kwargs,
            transport=httpx.MockTransport(handle),
        ),
    )
    assert CompanionModel(settings()).complete("系统提示", {"lesson": "问路"}) == {"text": "测试"}
    assert len(calls) == 1


@pytest.mark.parametrize("status", [302, 401, 402, 429, 500])
def test_provider_failures_do_not_expose_response_bodies(monkeypatch, status):
    calls = []

    def handle(request):
        calls.append(request)
        return httpx.Response(
            status,
            text="synthetic-test-secret provider-body",
            headers={"Location": "https://other.example/"},
        )

    client = httpx.Client
    monkeypatch.setattr(
        httpx,
        "Client",
        lambda **kwargs: client(
            **kwargs,
            transport=httpx.MockTransport(handle),
        ),
    )
    with pytest.raises(GenerationUnavailable) as error:
        CompanionModel(settings()).complete("prompt", {})
    assert "synthetic-test-secret" not in str(error.value)
    assert "provider-body" not in str(error.value)
    assert len(calls) == 1


def test_missing_config_and_invalid_url_do_not_send_credentials(monkeypatch):
    def forbidden(**kwargs):
        raise AssertionError("No external client should be created")

    monkeypatch.setattr(httpx, "Client", forbidden)
    config = settings()
    config.companion_base_url = "http://plain.example/v1"
    with pytest.raises(GenerationUnavailable):
        CompanionModel(config).complete("prompt", {})
    config.companion_base_url = ""
    with pytest.raises(GenerationUnavailable):
        CompanionModel(config).complete("prompt", {})
