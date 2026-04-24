from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class LLMProvider(ABC):
    @abstractmethod
    def format_response(
        self,
        user_message: str,
        tool_output: dict[str, Any],
        chat_history: list[dict[str, Any]],
        memory_summary: str,
    ) -> str:
        """Generate assistant output using tool output only."""
