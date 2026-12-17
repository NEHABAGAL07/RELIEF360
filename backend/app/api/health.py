from datetime import datetime, timezone
from fastapi import APIRouter

from app.core.config import get_settings
from app.core.database import check_database_status

router = APIRouter(tags=["health"])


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
