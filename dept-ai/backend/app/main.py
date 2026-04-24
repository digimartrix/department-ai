from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager, suppress
import asyncio

from fastapi import FastAPI, Request, Response
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.config import get_settings
from app.db import engine
from app.models import Base
from app.routes import admin, chat, classes, import_export, me, students, teachers
from app.services.runtime_monitor import record_request_event

settings = get_settings()
logger = logging.getLogger(__name__)


async def _db_keepalive_worker(interval_seconds: int) -> None:
    # Keep Neon warm during active local development to avoid long first-query latency after idle windows.
    while True:
        await asyncio.sleep(interval_seconds)
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
        except Exception as exc:  # pragma: no cover - non-fatal background path
            logger.warning("Database keepalive ping failed: %s", exc)


@asynccontextmanager
async def lifespan(_: FastAPI):
    keepalive_task: asyncio.Task[None] | None = None
    # Warm one pooled connection so first login/page query doesn't pay full cold-start cost.
    # Skip this for tests/local sqlite to avoid unnecessary startup overhead.
    if settings.environment != "test" and settings.database_url.startswith("postgresql"):
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
        except Exception as exc:  # pragma: no cover - non-fatal warmup path
            logger.warning("Database warmup failed: %s", exc)
        if settings.db_keepalive_enabled:
            interval = max(15, settings.db_keepalive_interval_seconds)
            keepalive_task = asyncio.create_task(_db_keepalive_worker(interval))
    try:
        yield
    finally:
        if keepalive_task is not None:
            keepalive_task.cancel()
            with suppress(asyncio.CancelledError):
                await keepalive_task


app = FastAPI(title=settings.app_name, version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(GZipMiddleware, minimum_size=800)


@app.middleware("http")
async def request_timing_middleware(request: Request, call_next):
    if not settings.request_timing_enabled:
        return await call_next(request)

    started_at = time.perf_counter()
    response: Response | None = None
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        return response
    finally:
        elapsed_ms = (time.perf_counter() - started_at) * 1000
        if response is not None:
            response.headers["X-Process-Time-Ms"] = f"{elapsed_ms:.2f}"
            response.headers["Server-Timing"] = f"app;dur={elapsed_ms:.2f}"

        if elapsed_ms >= settings.slow_request_threshold_ms:
            logger.warning(
                "slow_request method=%s path=%s status=%s elapsed_ms=%.2f",
                request.method,
                request.url.path,
                status_code,
                elapsed_ms,
            )
        if status_code >= 500 or elapsed_ms >= settings.slow_request_threshold_ms:
            record_request_event(
                method=request.method,
                path=request.url.path,
                status_code=status_code,
                duration_ms=elapsed_ms,
                slow_threshold_ms=settings.slow_request_threshold_ms,
            )


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


# Local SQLite convenience only. Postgres/Neon must use Alembic migrations.
if settings.database_url.startswith("sqlite"):
    Base.metadata.create_all(bind=engine)

app.include_router(me.router)
app.include_router(admin.router)
app.include_router(teachers.router)
app.include_router(students.router)
app.include_router(classes.router)
app.include_router(import_export.router)
app.include_router(chat.router)
