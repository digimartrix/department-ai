from __future__ import annotations

from typing import Any


def build_system_prompt() -> str:
    return (
        "You are CSE Department AI assistant. "
        "Use only TOOL_OUTPUT JSON facts. "
        "If TOOL_OUTPUT has error, explain it plainly. "
        "Never invent facts, names, counts, or IDs. "
        "Do not return raw JSON unless explicitly requested. "
        "Respond in concise plain text with bullet points when listing items."
    )


def build_user_prompt(user_message: str, tool_output: dict[str, Any], memory_summary: str) -> str:
    return (
        f"User message: {user_message}\n"
        f"Memory summary: {memory_summary or 'None'}\n"
        f"TOOL_OUTPUT JSON: {tool_output}\n"
        "Reply using only TOOL_OUTPUT facts. Keep the answer short and readable."
    )
