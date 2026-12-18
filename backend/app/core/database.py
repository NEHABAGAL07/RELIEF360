import json
import logging
from pathlib import Path
import re
from typing import Any, Generator
from urllib.parse import quote_plus
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import InterfaceError, OperationalError, ProgrammingError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import Settings, get_settings, normalize_database_url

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


_LOCAL_PG_HOSTS = {"localhost", "127.0.0.1", "::1", "db"}
_UNCONFIGURED_RDS_HOST = "rds-not-configured.invalid"


def describe_database_target(url: str | Any) -> dict[str, str | None]:
    """Return non-sensitive database target classification and host/db metadata."""
    try:
        parsed = url if hasattr(url, "host") else make_url(str(url))
    except Exception:
        return {"target_backend": "unknown", "database_host": None, "database_name": None}
    host = (parsed.host or "").strip()
    dbname = (parsed.database or "").strip() or None
    if host == _UNCONFIGURED_RDS_HOST:
        return {"target_backend": "unconfigured", "database_host": None, "database_name": dbname}
    if "rds.amazonaws.com" in host.lower():
        return {"target_backend": "aws_rds", "database_host": host, "database_name": dbname}
    if host.lower() in _LOCAL_PG_HOSTS:
        return {"target_backend": "local", "database_host": host, "database_name": dbname}
    return {"target_backend": "postgres", "database_host": host or None, "database_name": dbname}


def resolve_database_url(cfg: Settings) -> str:
    """
    Resolve the SQLAlchemy database URL from environment configuration or, when
    explicitly configured, AWS Secrets Manager without logging credentials.
    Enforces DB_PRIMARY_TARGET='rds' by rejecting accidental localhost URLs.
    """
    primary_target = (getattr(cfg, "db_primary_target", "rds") or "rds").strip().lower()
    secret_id = (getattr(cfg, "aws_secrets_manager_secret_id", "") or "").strip()
    resolved: str | None = None
    if secret_id:
        try:
            import boto3

            client = boto3.client("secretsmanager", region_name=getattr(cfg, "aws_region", "ap-south-1") or "ap-south-1")
            resp = client.get_secret_value(SecretId=secret_id)
            secret_str = resp.get("SecretString") or "{}"
            payload = json.loads(secret_str)
            if payload.get("url"):
                resolved = normalize_database_url(str(payload["url"]))
            else:
                username = quote_plus(str(payload["username"]))
                password = quote_plus(str(payload["password"]))
                host = str(payload["host"])
                port = int(payload.get("port", 5432))
                dbname = str(payload.get("dbname") or payload.get("database") or "resqx")
                resolved = f"postgresql+psycopg2://{username}:{password}@{host}:{port}/{dbname}"
        except Exception as exc:
            logger.error(
                "Failed loading RDS credentials from AWS Secrets Manager (%s): %s",
                secret_id,
                sanitize_db_error(str(exc)),
            )
            raise
    else:
        resolved = cfg.normalized_database_url

    if primary_target == "rds":
        info = describe_database_target(resolved)
        if info["target_backend"] == "local":
            raise RuntimeError(
                f"Refusing local PostgreSQL host '{info['database_host']}' while DB_PRIMARY_TARGET='rds'. "
                "Set an AWS RDS DATABASE_URL (or AWS_SECRETS_MANAGER_SECRET_ID), or explicitly set DB_PRIMARY_TARGET=local for Docker dev."
            )
    return resolved


def build_engine_connect_args(cfg: Settings, db_url: str | None = None) -> dict[str, Any]:
    """
    Build psycopg2 connect_args enforcing UTC session timezone, statement_timeout,
    and optional RDS TLS/SSL settings (DB_SSL_MODE / DB_SSL_ROOT_CERT).
    """
    resolved_url = db_url or cfg.normalized_database_url
    connect_args: dict[str, Any] = {"connect_timeout": cfg.db_connect_timeout}
    if resolved_url.startswith("postgresql"):
        pg_opts = ["-c timezone=utc"]
        if cfg.db_statement_timeout_ms > 0:
            pg_opts.append(f"-c statement_timeout={int(cfg.db_statement_timeout_ms)}")
        connect_args["options"] = " ".join(pg_opts)

        ssl_mode = (cfg.db_ssl_mode or "").strip()
        if ssl_mode and "sslmode=" not in resolved_url.lower():
            connect_args["sslmode"] = ssl_mode

        ssl_root_cert = (cfg.db_ssl_root_cert or "").strip()
        if ssl_root_cert and "sslrootcert=" not in resolved_url.lower():
            cert_path = Path(ssl_root_cert)
            if not cert_path.is_absolute():
                cert_path = Path(__file__).resolve().parents[3] / cert_path
            connect_args["sslrootcert"] = str(cert_path)
    return connect_args


settings = get_settings()
_database_url = resolve_database_url(settings)
_connect_args: dict[str, Any] = build_engine_connect_args(settings, _database_url)

engine = create_engine(
    _database_url,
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
    """Verify PostgreSQL connectivity, target backend, SSL state, PostGIS version, and schema."""
    target_info = describe_database_target(engine.url)
    status = {
        "connected": False,
        "target_backend": target_info["target_backend"],
        "database_host": target_info["database_host"],
        "database_name": target_info["database_name"],
        "postgres_version": None,
        "ssl_active": None,
        "postgis": False,
        "postgis_version": None,
        "pgvector": False,
        "alembic_revision": None,
        "schema_ready": False,
        "error_code": None,
        "error": None,
    }
    if target_info["target_backend"] == "unconfigured":
        status["error_code"] = "rds_not_configured"
        status["error"] = (
            "AWS RDS DATABASE_URL is not configured. Set DATABASE_URL (or AWS_SECRETS_MANAGER_SECRET_ID) in .env, "
            "or set DB_PRIMARY_TARGET=local for optional Docker development."
        )
        return status
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            status["connected"] = True
            try:
                pg_ver = conn.execute(text("SHOW server_version")).scalar()
                status["postgres_version"] = str(pg_ver) if pg_ver else None
            except Exception:
                status["postgres_version"] = None
            try:
                ssl_flag = conn.execute(
                    text("SELECT ssl FROM pg_stat_ssl WHERE pid = pg_backend_pid()")
                ).scalar()
                status["ssl_active"] = bool(ssl_flag) if ssl_flag is not None else None
            except Exception:
                status["ssl_active"] = None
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
                    status["alembic_revision"] = str(rev) if rev else None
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
