from __future__ import annotations

import uuid
from threading import Lock
from time import monotonic
from typing import TypedDict

from app.config import get_settings
from app.models import UserRole
from app.schemas import ChatSessionOut, ClassOut, TeacherOut

settings = get_settings()

_classes_cache: dict[str, tuple[float, list[ClassOut]]] = {}
_classes_cache_lock = Lock()
_teachers_cache: tuple[float, list[TeacherOut]] | None = None
_teachers_cache_lock = Lock()
_developer_teachers_cache: tuple[float, list[TeacherOut]] | None = None
_developer_teachers_cache_lock = Lock()
_chat_sessions_cache: dict[tuple[uuid.UUID, int], tuple[float, list[ChatSessionOut]]] = {}
_chat_sessions_cache_lock = Lock()
_admin_stats_cache: tuple[float, "AdminStatsCache"] | None = None
_admin_stats_cache_lock = Lock()


class AdminStatsCache(TypedDict):
    teachers: int
    students: int
    classes: int


def _classes_cache_key(user_id: uuid.UUID, role: UserRole) -> str:
    return f"{role.value}:{user_id}"


def get_cached_classes(user_id: uuid.UUID, role: UserRole) -> list[ClassOut] | None:
    ttl = settings.classes_list_cache_ttl_seconds
    if ttl <= 0:
        return None

    key = _classes_cache_key(user_id, role)
    now = monotonic()
    with _classes_cache_lock:
        cached = _classes_cache.get(key)
        if cached is None:
            return None
        expires_at, value = cached
        if expires_at <= now:
            _classes_cache.pop(key, None)
            return None
        return [item.model_copy(deep=True) for item in value]


def set_cached_classes(user_id: uuid.UUID, role: UserRole, classes: list[ClassOut]) -> None:
    ttl = settings.classes_list_cache_ttl_seconds
    if ttl <= 0:
        return

    key = _classes_cache_key(user_id, role)
    with _classes_cache_lock:
        _classes_cache[key] = (monotonic() + ttl, [item.model_copy(deep=True) for item in classes])


def invalidate_classes_cache(user_id: uuid.UUID | None = None, role: UserRole | None = None) -> None:
    with _classes_cache_lock:
        if user_id is None or role is None:
            _classes_cache.clear()
            return
        _classes_cache.pop(_classes_cache_key(user_id, role), None)


def get_cached_teachers() -> list[TeacherOut] | None:
    ttl = settings.classes_list_cache_ttl_seconds
    if ttl <= 0:
        return None

    now = monotonic()
    global _teachers_cache
    with _teachers_cache_lock:
        if _teachers_cache is None:
            return None
        expires_at, value = _teachers_cache
        if expires_at <= now:
            _teachers_cache = None
            return None
        return [item.model_copy(deep=True) for item in value]


def set_cached_teachers(teachers: list[TeacherOut]) -> None:
    ttl = settings.classes_list_cache_ttl_seconds
    if ttl <= 0:
        return

    global _teachers_cache
    with _teachers_cache_lock:
        _teachers_cache = (monotonic() + ttl, [item.model_copy(deep=True) for item in teachers])


def get_cached_developer_teachers() -> list[TeacherOut] | None:
    ttl = settings.classes_list_cache_ttl_seconds
    if ttl <= 0:
        return None

    now = monotonic()
    global _developer_teachers_cache
    with _developer_teachers_cache_lock:
        if _developer_teachers_cache is None:
            return None
        expires_at, value = _developer_teachers_cache
        if expires_at <= now:
            _developer_teachers_cache = None
            return None
        return [item.model_copy(deep=True) for item in value]


def set_cached_developer_teachers(teachers: list[TeacherOut]) -> None:
    ttl = settings.classes_list_cache_ttl_seconds
    if ttl <= 0:
        return

    global _developer_teachers_cache
    with _developer_teachers_cache_lock:
        _developer_teachers_cache = (monotonic() + ttl, [item.model_copy(deep=True) for item in teachers])


def invalidate_teachers_cache() -> None:
    global _teachers_cache
    global _developer_teachers_cache
    with _teachers_cache_lock:
        _teachers_cache = None
    with _developer_teachers_cache_lock:
        _developer_teachers_cache = None


def _chat_sessions_cache_key(user_id: uuid.UUID, limit: int) -> tuple[uuid.UUID, int]:
    return (user_id, limit)


def get_cached_chat_sessions(user_id: uuid.UUID, limit: int) -> list[ChatSessionOut] | None:
    ttl = settings.chat_sessions_cache_ttl_seconds
    if ttl <= 0:
        return None

    key = _chat_sessions_cache_key(user_id, limit)
    now = monotonic()
    with _chat_sessions_cache_lock:
        cached = _chat_sessions_cache.get(key)
        if cached is None:
            return None
        expires_at, value = cached
        if expires_at <= now:
            _chat_sessions_cache.pop(key, None)
            return None
        return [item.model_copy(deep=True) for item in value]


def set_cached_chat_sessions(user_id: uuid.UUID, limit: int, sessions: list[ChatSessionOut]) -> None:
    ttl = settings.chat_sessions_cache_ttl_seconds
    if ttl <= 0:
        return

    key = _chat_sessions_cache_key(user_id, limit)
    with _chat_sessions_cache_lock:
        _chat_sessions_cache[key] = (monotonic() + ttl, [item.model_copy(deep=True) for item in sessions])


def invalidate_chat_sessions_cache(user_id: uuid.UUID | None = None) -> None:
    with _chat_sessions_cache_lock:
        if user_id is None:
            _chat_sessions_cache.clear()
            return
        keys_to_delete = [cache_key for cache_key in _chat_sessions_cache if cache_key[0] == user_id]
        for cache_key in keys_to_delete:
            _chat_sessions_cache.pop(cache_key, None)


def get_cached_admin_stats() -> AdminStatsCache | None:
    ttl = settings.admin_stats_cache_ttl_seconds
    if ttl <= 0:
        return None

    now = monotonic()
    global _admin_stats_cache
    with _admin_stats_cache_lock:
        if _admin_stats_cache is None:
            return None
        expires_at, value = _admin_stats_cache
        if expires_at <= now:
            _admin_stats_cache = None
            return None
        return {
            "teachers": value["teachers"],
            "students": value["students"],
            "classes": value["classes"],
        }


def set_cached_admin_stats(stats: AdminStatsCache) -> None:
    ttl = settings.admin_stats_cache_ttl_seconds
    if ttl <= 0:
        return

    global _admin_stats_cache
    with _admin_stats_cache_lock:
        _admin_stats_cache = (
            monotonic() + ttl,
            {
                "teachers": int(stats["teachers"]),
                "students": int(stats["students"]),
                "classes": int(stats["classes"]),
            },
        )


def invalidate_admin_stats_cache() -> None:
    global _admin_stats_cache
    with _admin_stats_cache_lock:
        _admin_stats_cache = None
