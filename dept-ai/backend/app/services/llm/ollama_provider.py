from __future__ import annotations

from typing import Any

from app.services.llm.base import LLMProvider


class OllamaProvider(LLMProvider):
    def format_response(
        self,
        user_message: str,
        tool_output: dict[str, Any],
        chat_history: list[dict[str, Any]],
        memory_summary: str,
    ) -> str:
        return (
            "OllamaProvider is a future stub in this build. "
            "Switch to mock or api_key provider for active responses."
        )
