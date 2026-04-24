from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings

settings = get_settings()

_engine_kwargs: dict[str, object] = {
    # With Neon pooler, pre-ping adds an extra round-trip on every request.
    # Keep it configurable and default it off for lower latency.
    "pool_pre_ping": settings.db_pool_pre_ping,
    "pool_recycle": settings.neon_pool_recycle_seconds,
    "pool_use_lifo": True,
}

if settings.database_url.startswith("postgresql"):
    _engine_kwargs.update(
        {
            "pool_size": settings.neon_pool_size,
            "max_overflow": settings.neon_max_overflow,
            "pool_timeout": settings.neon_pool_timeout_seconds,
            "connect_args": {"connect_timeout": settings.db_connect_timeout_seconds},
        }
    )

engine = create_engine(settings.database_url, **_engine_kwargs)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
