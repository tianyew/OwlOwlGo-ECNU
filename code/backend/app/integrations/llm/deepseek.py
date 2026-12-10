"""Bounded DeepSeek analysis; no credentials or account identifiers enter prompts."""

import json

import httpx

from app.core.config import Settings


class AnalysisUnavailable(Exception):
    def __init__(self, message="学习建议暂不可用，请稍后重试。", *, reason="provider_unavailable"):
        self.reason = reason
        super().__init__(message)


class DeepSeekClient:
    def __init__(self, settings: Settings):
        self.settings = settings

    def complete(self, system_prompt: str, evidence: dict, *, max_tokens: int) -> str:
        key = self.settings.deepseek_api_key.get_secret_value().strip()
        if not key:
            raise AnalysisUnavailable(reason="not_configured")
        try:
            with httpx.Client(timeout=self.settings.deepseek_timeout) as client:
                response = client.post(
                    "https://api.deepseek.com/chat/completions",
                    headers={"Authorization": f"Bearer {key}"},
                    json={
                        "model": self.settings.deepseek_model,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": json.dumps(evidence, ensure_ascii=False)},
                        ],
                        "response_format": {"type": "json_object"},
                        "thinking": {"type": "disabled"},
                        "max_tokens": max_tokens,
                        "stream": False,
                    },
                )
                if response.status_code == 429:
                    raise AnalysisUnavailable(reason="rate_limited")
                response.raise_for_status()
                choice = response.json()["choices"][0]
                if choice.get("finish_reason") != "stop":
                    raise AnalysisUnavailable(reason="incomplete_response")
                content = choice["message"]["content"]
                if not isinstance(content, str) or not content.strip():
                    raise ValueError("Empty response")
                return content
        except httpx.TimeoutException:
            raise AnalysisUnavailable(reason="timeout") from None
        except (ValueError, KeyError, IndexError, TypeError):
            raise AnalysisUnavailable(reason="invalid_response") from None
        except httpx.HTTPError:
            # Never return upstream bodies, headers, API keys or raw model errors.
            raise AnalysisUnavailable(
                "学习建议暂不可用，请稍后重试。"
            ) from None
