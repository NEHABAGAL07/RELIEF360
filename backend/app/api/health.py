from datetime import datetime, timezone
from fastapi import APIRouter

from app.core.config import get_settings
from app.core.database import check_database_status

router = APIRouter(tags=["health"])


@router.get("/api/health")
def health_check():
    settings = get_settings()
    db_status = check_database_status()
    return {
        "status": "ok" if db_status["connected"] else "degraded",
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
