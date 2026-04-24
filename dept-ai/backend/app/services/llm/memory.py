from __future__ import annotations

import uuid
from datetime import datetime, timezone
from threading import Lock

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import ChatMemory

_memory_cache: dict[uuid.UUID, str] = {}
_memory_cache_lock = Lock()


def get_memory_summary(db: Session, session_id: uuid.UUID) -> str:
    with _memory_cache_lock:
        cached = _memory_cache.get(session_id)
        if cached is not None:
            return cached
    memory = db.scalar(select(ChatMemory).where(ChatMemory.session_id == session_id))
    summary = memory.summary if memory else ""
    with _memory_cache_lock:
        _memory_cache[session_id] = summary
    return summary


def build_memory_summary(existing_summary: str, user_message: str, assistant_message: str, max_chars: int = 3000) -> str:
    snippet = f"User: {user_message.strip()}\nAssistant: {assistant_message.strip()}"
    combined = f"{(existing_summary or '').strip()}\n{snippet}".strip()
    return combined[-max_chars:]


def save_memory_summary(db: Session, session_id: uuid.UUID, summary: str) -> str:
    now = datetime.now(timezone.utc)
    result = db.execute(
        update(ChatMemory)
        .where(ChatMemory.session_id == session_id)
        .values(summary=summary, updated_at=now)
    )
    if result.rowcount == 0:
        db.add(ChatMemory(session_id=session_id, summary=summary, updated_at=now))
    with _memory_cache_lock:
        _memory_cache[session_id] = summary
    return summary


def invalidate_memory_summary(session_id: uuid.UUID | None = None) -> None:
    with _memory_cache_lock:
        if session_id is None:
            _memory_cache.clear()
            return
        _memory_cache.pop(session_id, None)
