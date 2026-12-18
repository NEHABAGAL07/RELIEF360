from datetime import datetime, timezone
from fastapi import APIRouter, Response
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.database import check_database_status
from app.services.cache_service import dashboard_cache

router = APIRouter(tags=["health"])


@router.get("/")
def root_index():
    """Root API discovery endpoint preventing browser 404 on '/'."""
    settings = get_settings()
    return {
        "service": settings.app_name,
        "status": "ok",
        "docs": "/docs",
        "health": "/api/health",
        "database_health": "/api/health/db",
        "incidents": "/api/incidents",
    }


@router.get("/favicon.ico", include_in_schema=False)
def favicon():
    return Response(status_code=204)


@router.get("/api/health")
def health_check():
    settings = get_settings()
    db_status = check_database_status()
    is_healthy = bool(
        db_status.get("connected")
        and db_status.get("postgis")
        and db_status.get("schema_ready", True)
    )
    return {
        "status": "ok" if is_healthy else "degraded",
        "service": settings.app_name,
        "environment": settings.app_env,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "database": db_status,
        "providers": {
            "basemap": settings.basemap_provider,
            "geocoding": settings.geocoding_provider,
            "satellite": settings.satellite_provider,
            "llm": settings.llm_provider,
            "population": settings.population_dataset_provider,
            "dem": settings.dem_provider,
        },
    }


@router.get("/api/health/db")
def database_readiness():
    """Dedicated database/PostGIS readiness probe returning HTTP 503 when unhealthy."""
    settings = get_settings()
    db_status = check_database_status()
    is_healthy = bool(
        db_status.get("connected")
        and db_status.get("postgis")
        and db_status.get("schema_ready", True)
    )
    payload = {
        "status": "ok" if is_healthy else "unhealthy",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "database": db_status,
        "pool": {
            "pool_size": settings.db_pool_size,
            "max_overflow": settings.db_max_overflow,
            "pool_timeout": settings.db_pool_timeout,
            "pool_recycle": settings.db_pool_recycle,
        },
        "cache": dashboard_cache.stats(),
    }
    return JSONResponse(status_code=200 if is_healthy else 503, content=payload)
