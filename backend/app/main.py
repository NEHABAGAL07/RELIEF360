from contextlib import asynccontextmanager
import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import explore, health, impact, incidents, map_config, operations, satellite
from app.core.config import get_settings
from app.core.database import SessionLocal, check_database_status
from app.seeds.demo_seed import seed_demo_incident

logger = logging.getLogger("relief360")


@asynccontextmanager
async def lifespan(app: FastAPI):
    db_status = check_database_status()
    if db_status["connected"]:
        try:
            with SessionLocal() as db:
                seed_demo_incident(db)
        except Exception as exc:
            logger.warning("Startup demo seed skipped (run migrations first if schema not created): %s", exc)
    else:
        logger.warning("Database not reachable on startup: %s", db_status.get("error"))
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="RELIEF360 Disaster Intelligence API",
        version="0.1.0",
        description="India-first disaster intelligence, geospatial analysis, and rescue coordination API.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router)
    app.include_router(map_config.router)
    app.include_router(incidents.router)
    app.include_router(impact.router)
    app.include_router(operations.router)
    app.include_router(satellite.router)
    app.include_router(explore.router)

    return app


app = create_app()
