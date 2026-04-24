from __future__ import annotations

import re
from typing import Any

import httpx

from app.config import get_settings
from app.services.llm.base import LLMProvider
from app.services.llm.mock_provider import MockLLMProvider
from app.services.llm.prompt_builder import build_system_prompt, build_user_prompt


class ApiKeyProvider(LLMProvider):
    def __init__(self) -> None:
        self.settings = get_settings()
        self.fallback = MockLLMProvider()
        timeout = max(1.0, float(self.settings.llm_api_timeout_seconds))
        self.client = httpx.Client(
            timeout=httpx.Timeout(connect=min(2.0, timeout), read=timeout, write=min(2.0, timeout), pool=min(2.0, timeout)),
            limits=httpx.Limits(max_keepalive_connections=20, max_connections=50),
        )

    @staticmethod
    def _looks_like_raw_json_reply(text: str) -> bool:
        stripped = text.strip()
        if not stripped:
            return True
        if stripped.startswith("{") and ('"intent"' in stripped or '"tool_output"' in stripped or '"data"' in stripped):
            return True
        if stripped.startswith("```json") or stripped.startswith("```"):
            return True
        return False

    @staticmethod
    def _mentions_tool_payload(text: str) -> bool:
        lowered = text.lower()
        return any(token in lowered for token in ["tool_output", "intent", "timestamp", "\"data\""])

    @staticmethod
    def _fails_minimum_fact_check(text: str, tool_output: dict[str, Any]) -> bool:
        intent = tool_output.get("intent")
        data = tool_output.get("data", {})
        if intent == "count_students":
            expected = str(data.get("count", 0))
            return expected not in text
        return False

    def format_response(
        self,
        user_message: str,
        tool_output: dict[str, Any],
        chat_history: list[dict[str, Any]],
        memory_summary: str,
    ) -> str:
        deterministic = self.fallback.format_response(user_message, tool_output, chat_history, memory_summary)
        intent = str(tool_output.get("intent") or "")

        # Never wait on external model for tool/intent errors.
        if tool_output.get("error"):
            return deterministic

        # Fast path for common deterministic intents (best UX latency).
        if intent in {
            "count_students",
            "list_classes",
            "list_students",
            "student_lookup",
            "count_teachers",
            "list_teachers",
            "teacher_lookup",
            "top_cgpa",
            "export_class",
            "unsupported",
            "greeting",
        }:
            return deterministic

        if not self.settings.openai_api_key:
            return deterministic

        payload = {
            "model": self.settings.openai_model,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": build_system_prompt()},
                {
                    "role": "user",
                    "content": build_user_prompt(
                        user_message=user_message,
                        tool_output=tool_output,
                        memory_summary=memory_summary,
                    ),
                },
            ],
        }
        headers = {
            "Authorization": f"Bearer {self.settings.openai_api_key}",
            "Content-Type": "application/json",
        }

        try:
            response = self.client.post(self.settings.openai_base_url, headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()
            content = data["choices"][0]["message"]["content"].strip()
            if self._looks_like_raw_json_reply(content):
                return deterministic
            if self._mentions_tool_payload(content):
                return deterministic
            if self._fails_minimum_fact_check(content, tool_output):
                return deterministic
            # Basic hard-stop against very long, low-signal generations.
            if len(re.sub(r"\s+", " ", content)) > 2200:
                return deterministic
            return content
        except Exception:
            # Never fail chat due to provider format call; keep deterministic fallback.
            return deterministic
