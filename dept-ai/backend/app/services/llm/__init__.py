from __future__ import annotations

from app.config import get_settings
from app.services.llm.api_provider import ApiKeyProvider
from app.services.llm.base import LLMProvider
from app.services.llm.mock_provider import MockLLMProvider
from app.services.llm.ollama_provider import OllamaProvider


def get_llm_provider() -> LLMProvider:
    settings = get_settings()
    if settings.llm_provider == "api_key":
        return ApiKeyProvider()
    if settings.llm_provider == "ollama":
        return OllamaProvider()
    return MockLLMProvider()
