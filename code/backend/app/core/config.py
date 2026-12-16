"""Server-only configuration; environment variables override backend/.env."""

from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )
    deepseek_api_key: SecretStr = SecretStr("")
    deepseek_model: str = "deepseek-flash"
    deepseek_timeout: float = Field(default=45, ge=1, le=120)
    # Assistant configuration is independent of the existing pretest model.
    companion_api_key: SecretStr = SecretStr("")
    companion_base_url: str = ""
    companion_model: str = ""
    companion_timeout: float = Field(default=45, ge=1, le=120)
    companion_recent_rounds: int = Field(default=6, ge=1, le=12)
    companion_context_tokens: int = Field(default=6000, ge=3000, le=32000)
    companion_summary_tokens: int = Field(default=800, ge=500, le=2000)
    companion_memory_days: int = Field(default=30, ge=1, le=90)
    companion_memory_worker_seconds: float = Field(default=2, ge=0.1, le=60)
    database_url: SecretStr = SecretStr("")
    # auto preserves JSON fixtures; DATABASE_URL is only used by explicit legacy/import tools.
    owl_account_backend: Literal["auto", "mongodb", "json"] = "auto"
    mongodb_uri: SecretStr = SecretStr("")
    mongodb_database: str = Field(default="owlowlgo", min_length=1)
    mongodb_timeout_ms: int = Field(default=5000, ge=100, le=30000)
    rag_enabled: bool = False
    rag_backend: Literal["mongodb", "postgres"] = "mongodb"
    rag_vector_index: str = Field(default="owl_knowledge_v1", pattern=r"^[a-zA-Z0-9_-]+$")
    rag_publication_timeout: float = Field(default=20, ge=1, le=60)
    rag_ingest_user_ids: list[UUID] = Field(default_factory=list)
    rag_embedding_base_url: str = ""
    rag_ollama_docker_base_url: str = ""
    rag_embedding_api_key: SecretStr = SecretStr("")
    rag_embedding_model: str = "text-embedding-v4"
    rag_embedding_revision: str = "1"
    rag_embedding_dimensions: int = Field(default=1024, ge=1, le=16000)
    rag_embedding_batch_size: int = Field(default=10, ge=1, le=10)
    rag_embedding_timeout: float = Field(default=15, ge=1, le=60)
    owl_log_file: Path = BACKEND_ROOT / "logs" / "app.log"
    owl_log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    owl_log_max_bytes: int = Field(default=10 * 1024 * 1024, ge=1)
    owl_log_backup_count: int = Field(default=5, ge=1)
    owl_account_file: Path = BACKEND_ROOT / "local-data" / "accounts.json"
    owl_learning_file: Path | None = None
    owl_secure_cookies: bool = False
    owl_seed_demo_account: bool = False
    owl_session_seconds: int = Field(default=7 * 24 * 60 * 60, ge=60, le=30 * 24 * 60 * 60)
    owl_auth_window_seconds: int = Field(default=300, ge=1, le=3600)
    owl_login_account_limit: int = Field(default=10, ge=1)
    owl_login_ip_limit: int = Field(default=60, ge=1)
    owl_register_ip_limit: int = Field(default=20, ge=1)
    content_usernames: str = "admin"
    owl_local_posttest_bank: str = ""

    @property
    def rag_embedding_request_url(self) -> str:
        """Route local Ollama through Docker without changing the stored embedding key."""
        url = self.rag_embedding_base_url.rstrip("/")
        if self.rag_ollama_docker_base_url and url in {
            "http://127.0.0.1:11434/v1",
            "http://localhost:11434/v1",
        }:
            return self.rag_ollama_docker_base_url.rstrip("/")
        return url
