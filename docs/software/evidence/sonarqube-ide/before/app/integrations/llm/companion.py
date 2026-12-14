"""Bounded OpenAI-compatible assistant calls; no automatic paid retries."""

import json
from urllib.parse import urlsplit

import httpx


class GenerationUnavailable(Exception):
    def __init__(self, reason="provider_unavailable"):
        self.reason = reason
        super().__init__("AI 暂不可用。")


class CompanionModel:
    def __init__(self, settings):
        self.settings = settings
        self.name = settings.companion_model

    def complete(self, prompt, evidence):
        key = self.settings.companion_api_key.get_secret_value().strip()
        base = self.settings.companion_base_url.rstrip("/")
        url = urlsplit(base)
        if not key or not self.name or not base:
            raise GenerationUnavailable("not_configured")
        if (
            url.scheme != "https"
            or not url.hostname
            or url.username
            or url.password
            or (url.query or url.fragment)
        ):
            raise GenerationUnavailable("invalid_configuration")
        try:
            with httpx.Client(timeout=self.settings.companion_timeout, follow_redirects=False) as c:
                response = c.post(
                    base + "/chat/completions",
                    headers={"Authorization": f"Bearer {key}"},
                    json={
                        "model": self.name,
                        "messages": [
                            {"role": "system", "content": prompt},
                            {"role": "user", "content": json.dumps(evidence, ensure_ascii=False)},
                        ],
                        "response_format": {"type": "json_object"},
                        "max_tokens": 1500,
                        "stream": False,
                    },
                )
                if response.status_code == 429:
                    raise GenerationUnavailable("rate_limited")
                response.raise_for_status()
                if len(response.content) > 100_000:
                    raise ValueError("Oversized model response")
                choice = response.json()["choices"][0]
                if choice.get("finish_reason") != "stop":
                    raise ValueError("Incomplete generation")
                content = choice["message"]["content"]
                if not isinstance(content, str) or not content.strip():
                    raise ValueError("Empty generation")
                return json.loads(content)
        except httpx.TimeoutException:
            raise GenerationUnavailable("timeout") from None
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
            # Provider bodies and exceptions can contain credentials. Do not log/rethrow them.
            raise GenerationUnavailable() from None
