import logging
import re
from typing import Generator
from sqlalchemy import create_engine, text
from sqlalchemy.exc import InterfaceError, OperationalError, ProgrammingError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings

logger = logging.getLogger("relief360.database")


def sanitize_db_error(message: str) -> str:
    """Redact any embedded credentials from exception strings before logging or returning."""
    return re.sub(r"://([^:@/\s]+):([^@/\s]+)@", r"://\1:***@", message)


def classify_database_error(exc: Exception) -> dict:
    """
    Classify SQLAlchemy / psycopg2 failures into stable categories so server logs
    distinguish server availability, auth, missing DB, permissions, PostGIS, and migrations
    without exposing credentials to callers.
    """
    raw_msg = sanitize_db_error(str(exc))
    msg_lower = raw_msg.lower()
    orig = getattr(exc, "orig", exc)
    pgcode = getattr(orig, "pgcode", None)

    if (
        pgcode in {"28P01", "28000"}
        or "password authentication failed" in msg_lower
        or "no pg_hba.conf entry" in msg_lower
        or "authentication failed" in msg_lower
        or ("role " in msg_lower and "does not exist" in msg_lower)
    ):
        return {
            "error_code": "db_auth_failed",
            "http_status": 503,
            "log_category": "PostgreSQL authentication/role error",
            "user_message": "Database authentication failed: verify the configured PostgreSQL role and password.",
            "safe_detail": raw_msg,
        }

    if pgcode == "3D000" or ("database " in msg_lower and "does not exist" in msg_lower):
        return {
            "error_code": "db_not_found",
            "http_status": 503,
            "log_category": "PostgreSQL database missing",
            "user_message": "Configured PostgreSQL database does not exist. Create it and run 'alembic upgrade head'.",
            "safe_detail": raw_msg,
        }

    if pgcode == "42501" or any(
        tok in msg_lower for tok in ("permission denied", "insufficientprivilege", "must be owner of")
    ):
        return {
            "error_code": "db_permission_denied",
            "http_status": 503,
            "log_category": "PostgreSQL permission error",
            "user_message": "Database role lacks required permissions on schema, tables, or sequences.",
            "safe_detail": raw_msg,
        }

    if (
        pgcode in {"08001", "08004", "08006"}
        or any(
            tok in msg_lower
            for tok in (
                "connection refused",
                "could not connect",
                "timeout expired",
                "connection to server at",
                "network is unreachable",
                "server closed the connection",
            )
        )
    ):
        return {
            "error_code": "pg_server_unavailable",
            "http_status": 503,
            "log_category": "PostgreSQL server unavailable",
            "user_message": "PostgreSQL server is unavailable or unreachable at the configured host and port.",
            "safe_detail": raw_msg,
        }

    if any(
        tok in msg_lower
        for tok in (
            "postgis",
            'type "geometry" does not exist',
            "extension \"postgis\"",
        )
    ):
        return {
            "error_code": "postgis_missing",
            "http_status": 503,
            "log_category": "PostGIS extension missing",
            "user_message": "PostGIS extension is missing or disabled in the target database. Enable PostGIS and run migrations.",
            "safe_detail": raw_msg,
        }

    if any(
        tok in msg_lower
        for tok in ("alembic", "migration", "can't locate revision", "target database is not up to date")
    ):
        return {
            "error_code": "migration_failed",
            "http_status": 503,
            "log_category": "Database migration failure",
            "user_message": "Database migration state is incomplete or failed. Run 'alembic upgrade head' inside backend/.",
            "safe_detail": raw_msg,
        }

    if (
        pgcode == "42P01"
        or isinstance(exc, ProgrammingError)
        or "undefinedtable" in msg_lower
        or ("relation " in msg_lower and "does not exist" in msg_lower)
    ):
        return {
            "error_code": "schema_not_migrated",
            "http_status": 503,
            "log_category": "Missing database tables",
            "user_message": "Database connected, but RESQ-X tables are missing. Run 'alembic upgrade head' inside backend/.",
            "safe_detail": raw_msg,
        }

    if isinstance(exc, (OperationalError, InterfaceError)):
        return {
            "error_code": "pg_server_unavailable",
            "http_status": 503,
            "log_category": "PostgreSQL server unavailable",
            "user_message": "PostgreSQL connection failed: verify database server status and connection settings.",
            "safe_detail": raw_msg,
        }

    return {
        "error_code": "database_query_error",
        "http_status": 500,
        "log_category": "Database query error",
        "user_message": "Database query error occurred. Check backend logs for details.",
        "safe_detail": raw_msg,
    }


class Base(DeclarativeBase):
    pass


settings = get_settings()

_connect_args: dict = {"connect_timeout": settings.db_connect_timeout}
if settings.normalized_database_url.startswith("postgresql"):
    _pg_opts = ["-c timezone=utc"]
    if settings.db_statement_timeout_ms > 0:
        _pg_opts.append(f"-c statement_timeout={int(settings.db_statement_timeout_ms)}")
    _connect_args["options"] = " ".join(_pg_opts)

engine = create_engine(
    settings.normalized_database_url,
    pool_pre_ping=True,
    pool_size=settings.db_pool_size,
    max_overflow=settings.db_max_overflow,
    pool_timeout=settings.db_pool_timeout,
    pool_recycle=settings.db_pool_recycle,
    echo=settings.db_echo,
    connect_args=_connect_args,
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
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def ensure_postgis_extensions() -> None:
    """Idempotently enable required PostgreSQL/PostGIS extensions on the active DB."""
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS pgcrypto"))


def check_database_status() -> dict:
    """Verify PostgreSQL connectivity, PostGIS version/SRID 4326, optional pgvector, and migrated schema."""
    status = {
        "connected": False,
        "postgis": False,
        "postgis_version": None,
        "pgvector": False,
        "schema_ready": False,
        "error_code": None,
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
            except Exception as exc:
                status["postgis"] = False
                info = classify_database_error(exc)
                status["error_code"] = (
                    "db_permission_denied" if info["error_code"] == "db_permission_denied" else "postgis_missing"
                )
                status["error"] = info["user_message"]
                logger.warning("%s: %s", info["log_category"], info["safe_detail"])
            try:
                vec = conn.execute(
                    text("SELECT extname FROM pg_extension WHERE extname = 'vector'")
                ).scalar()
                status["pgvector"] = bool(vec)
            except Exception:
                status["pgvector"] = False
            try:
                tbl = conn.execute(text("SELECT to_regclass('public.disaster_incidents')")).scalar()
                alembic_tbl = conn.execute(text("SELECT to_regclass('public.alembic_version')")).scalar()
                rev = None
                if alembic_tbl:
                    rev = conn.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).scalar()
                if tbl:
                    conn.execute(text("SELECT id FROM public.disaster_incidents LIMIT 1"))
                    status["schema_ready"] = True
                else:
                    status["schema_ready"] = False
                    if status["error_code"] is None:
                        if alembic_tbl and rev:
                            status["error_code"] = "migration_failed"
                            status["error"] = (
                                f"Alembic revision '{rev}' is recorded, but core RESQ-X tables are missing."
                            )
                            logger.error("Database migration inconsistency: %s", status["error"])
                        else:
                            status["error_code"] = "schema_not_migrated"
                            status["error"] = (
                                "Required RESQ-X tables do not exist yet. Run 'alembic upgrade head' inside backend/."
                            )
                            logger.warning("Missing database tables: schema not migrated yet.")
            except Exception as exc:
                status["schema_ready"] = False
                info = classify_database_error(exc)
                if status["error_code"] is None:
                    status["error_code"] = info["error_code"]
                    status["error"] = info["user_message"]
                logger.error("%s during schema verification: %s", info["log_category"], info["safe_detail"])
    except Exception as exc:
        info = classify_database_error(exc)
        status["error_code"] = info["error_code"]
        status["error"] = info["user_message"]
        logger.error("%s [%s]: %s", info["log_category"], exc.__class__.__name__, info["safe_detail"])
    return status
