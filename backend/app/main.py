import asyncio
from collections import defaultdict, deque
from contextlib import asynccontextmanager
import logging
import time
import uuid
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.api import (
    command_center,
    copilot,
    explore,
    health,
    impact,
    incidents,
    map_config,
    operations,
    preparedness,
    realtime,
    reports,
    satellite,
    satellite_download,
    telemetry,
    watch,
)
from app.core.config import get_settings
from app.core.database import SessionLocal, check_database_status, classify_database_error
from app.core.logging_config import configure_logging
from app.seeds.seed_runner import seed_all
from copilot_llm import router as copilot_v2_router

logger = logging.getLogger("relief360")

# Simple sliding-window in-memory rate limiter keyed by client IP
_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)


async def _watch_scheduler_loop(interval_minutes: int) -> None:
    from app.services.watch_service import sync_all_providers

    delay = max(60, interval_minutes * 60)
    while True:
        await asyncio.sleep(delay)
        try:
            with SessionLocal() as db:
                await sync_all_providers(db, actor_role="scheduler")
        except Exception as exc:
            logger.warning("Scheduled Disaster Watch sync failed: %s", exc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    for sec_issue in settings.validate_production_security():
        logger.warning("SECURITY CONFIGURATION WARNING: %s", sec_issue)
    db_status = check_database_status()
    if db_status["connected"] and db_status.get("schema_ready", True):
        logger.info(
            "Database ready [target=%s, host=%s, db=%s, pg=%s, postgis=%s, ssl=%s, alembic=%s]",
            db_status.get("target_backend"),
            db_status.get("database_host"),
            db_status.get("database_name"),
            db_status.get("postgres_version"),
            db_status.get("postgis_version"),
            db_status.get("ssl_active"),
            db_status.get("alembic_revision"),
        )
        try:
            with SessionLocal() as db:
                seed_all(db, include_demo=True)
        except Exception as exc:
            info = classify_database_error(exc)
            logger.warning(
                "Startup demo seed failed (%s): %s",
                info["log_category"],
                info["safe_detail"],
            )
    elif db_status["connected"]:
        logger.warning(
            "Database connected on startup, but schema/extensions incomplete [%s]: %s",
            db_status.get("error_code"),
            db_status.get("error"),
        )
    else:
        logger.warning(
            "Database unavailable on startup [%s]: %s",
            db_status.get("error_code"),
            db_status.get("error"),
        )

    watch_task = None
    if settings.watch_sync_enabled and db_status["connected"] and db_status.get("schema_ready", True):
        watch_task = asyncio.create_task(_watch_scheduler_loop(settings.watch_sync_interval_minutes))

    try:
        yield
    finally:
        if watch_task is not None:
            watch_task.cancel()


_SSE_EXEMPT_PREFIXES = ("/api/copilot/v2/stream", "/api/copilot/v2/chat-with-files")
_MAX_RATE_BUCKET_IPS = 4096


class _SseSafeGZipMiddleware:
    """Apply GZip compression to REST/GeoJSON payloads while bypassing SSE streams."""

    def __init__(self, app, minimum_size: int = 1024):
        self.app = app
        self.gzip = GZipMiddleware(app, minimum_size=minimum_size)

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http" or scope.get("path", "").startswith(_SSE_EXEMPT_PREFIXES):
            await self.app(scope, receive, send)
            return
        await self.gzip(scope, receive, send)


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    app = FastAPI(
        title="RELIEF360 Disaster Intelligence API",
        version="0.2.0",
        description="India-first disaster intelligence, geospatial analysis, and rescue coordination API.",
        lifespan=lifespan,
    )

    app.add_middleware(_SseSafeGZipMiddleware, minimum_size=1024)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(SQLAlchemyError)
    async def sqlalchemy_exception_handler(request: Request, exc: SQLAlchemyError):
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        info = classify_database_error(exc)
        log_fn = logger.exception if info["http_status"] >= 500 else logger.error
        log_fn(
            "%s [%s -> %s] on %s %s (request_id=%s): %s",
            info["log_category"],
            exc.__class__.__name__,
            info["error_code"],
            request.method,
            request.url.path,
            request_id,
            info["safe_detail"],
        )
        return JSONResponse(
            status_code=info["http_status"],
            content={
                "error_code": info["error_code"],
                "detail": info["user_message"],
                "request_id": request_id,
            },
        )

    @app.middleware("http")
    async def security_and_observability_middleware(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        start = time.perf_counter()

        content_len = request.headers.get("content-length")
        if content_len:
            try:
                if int(content_len) > settings.max_request_body_bytes:
                    return JSONResponse(
                        status_code=413,
                        content={"detail": "Request payload exceeds maximum allowed size."},
                    )
            except ValueError:
                pass

        path = request.url.path
        if (
            request.method != "OPTIONS"
            and path.startswith("/api/")
            and path != "/api/health"
            and settings.rate_limit_requests_per_minute > 0
        ):
            client_ip = request.client.host if request.client else "unknown"
            now = time.monotonic()
            cutoff = now - 60.0
            if len(_RATE_BUCKETS) > _MAX_RATE_BUCKET_IPS:
                stale_ips = [
                    ip for ip, q in _RATE_BUCKETS.items() if not q or q[-1] < cutoff
                ]
                for ip in stale_ips:
                    del _RATE_BUCKETS[ip]
            bucket = _RATE_BUCKETS[client_ip]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= settings.rate_limit_requests_per_minute:
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Rate limit exceeded. Retry shortly."},
                    headers={"Retry-After": "60", "X-Request-ID": request_id},
                )
            bucket.append(now)

        try:
            response = await call_next(request)
        except Exception:
            logger.exception(
                "Unhandled server exception",
                extra={"request_id": request_id, "method": request.method, "path": path},
            )
            return JSONResponse(
                status_code=500,
                content={"detail": "Internal server error.", "request_id": request_id},
            )

        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "http_request",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": path,
                "status_code": response.status_code,
                "duration_ms": elapsed_ms,
            },
        )
        return response

    app.include_router(health.router)
    app.include_router(map_config.router)
    app.include_router(incidents.router)
    app.include_router(impact.router)
    app.include_router(operations.router)
    app.include_router(satellite.router)
    app.include_router(satellite_download.router)
    app.include_router(explore.router)
    app.include_router(command_center.router)
    app.include_router(realtime.router)
    app.include_router(reports.router)
    app.include_router(preparedness.router)
    app.include_router(watch.router)
    app.include_router(copilot.router)
    app.include_router(telemetry.router)
    app.include_router(copilot_v2_router)

    return app


app = create_app()
