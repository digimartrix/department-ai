from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "CSE Department AI Chatbot"
    environment: str = "development"
    database_url: str = Field(
        default="sqlite+pysqlite:///./dept_ai.db",
        description="Neon connection string in production."
    )

    jwt_secret_key: str = "change-this-in-production"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 120

    llm_provider: Literal["mock", "api_key", "ollama"] = "mock"
    openai_api_key: str | None = None
    openai_model: str = "gpt-4o-mini"
    openai_base_url: str = "https://api.openai.com/v1/chat/completions"
    llm_api_timeout_seconds: float = 6.0
    teacher_default_password: str = "Teacher@123"
    developer_usernames: str = ""

    export_token_ttl_minutes: int = 20

    frontend_base_url: str = "http://localhost:3000"
    backend_base_url: str = "http://localhost:8000"
    cors_origins: str = "http://localhost:3000"

    neon_pool_size: int = 5
    neon_max_overflow: int = 5
    neon_pool_timeout_seconds: int = 20
    neon_pool_recycle_seconds: int = 1800
    db_connect_timeout_seconds: int = 10
    db_pool_pre_ping: bool = False
    db_keepalive_enabled: bool = True
    db_keepalive_interval_seconds: int = 45
    auth_user_cache_ttl_seconds: int = 30
    classes_list_cache_ttl_seconds: int = 15
    admin_stats_cache_ttl_seconds: int = 15
    chat_sessions_cache_ttl_seconds: int = 10

    request_timing_enabled: bool = True
    slow_request_threshold_ms: int = 750

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def developer_usernames_set(self) -> set[str]:
        return {item.strip().lower() for item in self.developer_usernames.split(",") if item.strip()}


@lru_cache
def get_settings() -> Settings:
    return Settings()
