from typing import Generator
from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


settings = get_settings()

engine = create_engine(
    settings.normalized_database_url,
    pool_pre_ping=True,
    connect_args={"connect_timeout": 2},
    future=True,
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
    class_=Session,
)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database_status() -> dict:
    """Verify PostgreSQL connectivity, PostGIS version, and pgvector availability."""
    status = {
        "connected": False,
        "postgis": False,
        "postgis_version": None,
        "pgvector": False,
        "error": None,
    }
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            status["connected"] = True
            try:
                pgis = conn.execute(text("SELECT PostGIS_Version()")).scalar()
                status["postgis"] = True
                status["postgis_version"] = str(pgis)
            except Exception:
                status["postgis"] = False
            try:
                vec = conn.execute(
                    text("SELECT extname FROM pg_extension WHERE extname = 'vector'")
                ).scalar()
                status["pgvector"] = bool(vec)
            except Exception:
                status["pgvector"] = False
    except Exception as exc:
        status["error"] = str(exc)
    return status
