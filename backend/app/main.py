from contextlib import asynccontextmanager
import logging
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

<<<<<<< HEAD
from app.api import explore, health, impact, incidents, map_config, operations, satellite
=======
from app.api import command_center, explore, health, impact, incidents, map_config, operations, satellite
>>>>>>> 050708e (command center)
from app.core.config import get_settings
from app.core.database import SessionLocal, check_database_status, classify_database_error
from app.seeds.demo_seed import seed_demo_incident

logger = logging.getLogger("relief360")


@asynccontextmanager
async def lifespan(app: FastAPI):
    db_status = check_database_status()
    if db_status["connected"] and db_status.get("schema_ready", True):
        try:
            with SessionLocal() as db:
                seed_demo_incident(db)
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

    @app.exception_handler(SQLAlchemyError)
    async def sqlalchemy_exception_handler(_request: Request, exc: SQLAlchemyError):
        info = classify_database_error(exc)
        logger.error(
            "%s [%s -> %s]: %s",
            info["log_category"],
            exc.__class__.__name__,
            info["error_code"],
            info["safe_detail"],
        )
        return JSONResponse(
            status_code=info["http_status"],
            content={
                "error_code": info["error_code"],
                "detail": info["user_message"],
            },
        )

    app.include_router(health.router)
    app.include_router(map_config.router)
    app.include_router(incidents.router)
    app.include_router(impact.router)
    app.include_router(operations.router)
    app.include_router(satellite.router)
    app.include_router(explore.router)
<<<<<<< HEAD
=======
    app.include_router(command_center.router)
>>>>>>> 050708e (command center)

    return app


app = create_app()
