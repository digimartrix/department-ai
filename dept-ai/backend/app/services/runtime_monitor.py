from __future__ import annotations

from collections import deque
from datetime import datetime, timedelta, timezone
from threading import Lock
from typing import TypedDict


class RuntimeRequestEvent(TypedDict):
    timestamp: datetime
    method: str
    path: str
    status_code: int
    duration_ms: float
    is_slow: bool
    is_server_error: bool


_MAX_EVENTS = 4000
_events: deque[RuntimeRequestEvent] = deque(maxlen=_MAX_EVENTS)
_events_lock = Lock()


def record_request_event(method: str, path: str, status_code: int, duration_ms: float, slow_threshold_ms: int) -> None:
    event: RuntimeRequestEvent = {
        "timestamp": datetime.now(timezone.utc),
        "method": method.upper(),
        "path": path,
        "status_code": int(status_code),
        "duration_ms": float(duration_ms),
        "is_slow": duration_ms >= float(slow_threshold_ms),
        "is_server_error": int(status_code) >= 500,
    }
    with _events_lock:
        _events.append(event)


def clear_runtime_events() -> None:
    with _events_lock:
        _events.clear()


def get_runtime_snapshot(hours: int = 24, limit: int = 20) -> tuple[int, int, list[RuntimeRequestEvent], list[RuntimeRequestEvent]]:
    since = datetime.now(timezone.utc) - timedelta(hours=max(1, hours))
    with _events_lock:
        events = [event for event in _events if event["timestamp"] >= since]

    slow_events = [event for event in events if event["is_slow"]]
    error_events = [event for event in events if event["is_server_error"]]

    recent_slow = sorted(slow_events, key=lambda event: event["timestamp"], reverse=True)[:limit]
    recent_errors = sorted(error_events, key=lambda event: event["timestamp"], reverse=True)[:limit]
    return len(slow_events), len(error_events), recent_slow, recent_errors
