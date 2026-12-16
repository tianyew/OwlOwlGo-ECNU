"""Bounded OpenAI-compatible embedding adapter, independent of chat models."""

import hashlib
import ipaddress
import math
from typing import Protocol
from urllib.parse import urlsplit

import httpx

from app.core.config import Settings


class EmbeddingUnavailable(Exception):
    def __init__(self, message="向量服务暂不可用。", *, reason="unavailable"):
        self.reason = reason
        super().__init__(message)


def local_endpoint(base_url: str) -> bool:
    """Bypass shell proxies for loopback and the Docker host."""
    host = urlsplit(base_url).hostname
    if host and host.lower().rstrip(".") in {"localhost", "host.docker.internal"}:
        return True
    try:
        return ipaddress.ip_address(host or "").is_loopback
    except ValueError:
        return False


class Embedder(Protocol):
    key: str
    dimensions: int

    def embed(self, texts: list[str]) -> list[list[float]]: ...


def validate_vectors(vectors, count: int, dimensions: int) -> list[list[float]]:
    if not isinstance(vectors, list) or len(vectors) != count:
        raise ValueError("Embedding count mismatch")
    for vector in vectors:
        if not isinstance(vector, list) or len(vector) != dimensions:
            raise ValueError("Embedding dimension mismatch")
        if any(type(x) not in (int, float) or not math.isfinite(x) for x in vector):
            raise ValueError("Non-finite embedding")
        norm = math.hypot(*vector)
        if not math.isfinite(norm) or norm == 0:
            raise ValueError("Invalid embedding norm")
    return vectors


class CompatibleEmbedder:
    def __init__(self, settings: Settings, *, transport: httpx.BaseTransport | None = None):
        self.settings = settings
        self.transport = transport
        self.dimensions = settings.rag_embedding_dimensions
        identity = (
            f"{settings.rag_embedding_base_url.rstrip('/')}|"
            f"{settings.rag_embedding_model}|{self.dimensions}|"
            f"{settings.rag_embedding_revision}"
        )
        self.key = hashlib.sha256(identity.encode()).hexdigest()

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        settings = self.settings
        key = settings.rag_embedding_api_key.get_secret_value().strip()
        base_url = settings.rag_embedding_request_url
        local = local_endpoint(base_url)
        if not key or not base_url or not settings.rag_embedding_model or (
            key == "ollama" and base_url.startswith("https://") and not local
        ):
            raise EmbeddingUnavailable(
                "请检查后端 .env 中的 RAG_EMBEDDING_BASE_URL、"
                "RAG_EMBEDDING_MODEL 和 RAG_EMBEDDING_API_KEY。",
                reason="not_configured",
            )
        try:
            vectors = []
            with httpx.Client(
                timeout=settings.rag_embedding_timeout,
                transport=self.transport,
                follow_redirects=False,
                trust_env=not local,
            ) as client:
                for start in range(0, len(texts), settings.rag_embedding_batch_size):
                    batch = texts[start : start + settings.rag_embedding_batch_size]
                    response = client.post(
                        base_url + "/embeddings",
                        headers={"Authorization": f"Bearer {key}"},
                        json={
                            "model": settings.rag_embedding_model,
                            "input": batch,
                            "dimensions": self.dimensions,
                            "encoding_format": "float",
                        },
                    )
                    response.raise_for_status()
                    data = response.json()["data"]
                    indices = [item["index"] for item in data]
                    if any(type(i) is not int for i in indices) or sorted(indices) != list(
                        range(len(batch))
                    ):
                        raise ValueError("Invalid embedding indices")
                    ordered = sorted(data, key=lambda item: item["index"])
                    vectors.extend(
                        validate_vectors(
                            [item["embedding"] for item in ordered],
                            len(batch),
                            self.dimensions,
                        )
                    )
            return vectors
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            reason = "http_error"
            if status in (401, 403):
                reason = "access_denied"
                message = f"向量服务返回 HTTP {status}，请检查密钥、访问权限或调用额度。"
            elif status == 404:
                reason = "not_found"
                message = "向量服务返回 HTTP 404，请检查向量接口基地址和模型名称。"
            else:
                message = f"向量服务返回 HTTP {status}，请检查服务状态。"
            raise EmbeddingUnavailable(message, reason=reason) from None
        except httpx.TimeoutException:
            raise EmbeddingUnavailable(
                "向量请求超时，请检查服务状态和 RAG_EMBEDDING_TIMEOUT。",
                reason="timeout",
            ) from None
        except httpx.ProxyError:
            raise EmbeddingUnavailable(
                "向量请求的代理连接失败，请检查终端代理配置。",
                reason="proxy_failed",
            ) from None
        except httpx.ConnectError:
            raise EmbeddingUnavailable(
                "无法连接向量服务，请检查接口基地址及网络连接。",
                reason="connection_failed",
            ) from None
        except httpx.HTTPError:
            raise EmbeddingUnavailable(
                "向量服务连接中断，请检查服务状态后重试。",
                reason="transport_failed",
            ) from None
        except (ValueError, KeyError, TypeError, OverflowError):
            raise EmbeddingUnavailable(
                "向量响应格式、数量或维度不匹配；请检查模型及 RAG_EMBEDDING_DIMENSIONS。",
                reason="invalid_response",
            ) from None
