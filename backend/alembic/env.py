from logging.config import fileConfig
from sqlalchemy import create_engine, pool
from alembic import context
import geoalchemy2  # noqa: F401

from app.core.config import get_settings
from app.core.database import (
    Base,
    build_engine_connect_args,
    describe_database_target,
    resolve_database_url,
)
import app.models  # noqa: F401

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

settings = get_settings()
_resolved_url = resolve_database_url(settings)
if describe_database_target(_resolved_url)["target_backend"] == "unconfigured":
    raise RuntimeError(
        "DATABASE_URL or AWS_SECRETS_MANAGER_SECRET_ID must be set when DB_PRIMARY_TARGET='rds' "
        "(or set DB_PRIMARY_TARGET=local for optional local Docker PostgreSQL)."
    )
config.set_main_option("sqlalchemy.url", _resolved_url)

target_metadata = Base.metadata

POSTGIS_SYSTEM_TABLES = {
    "spatial_ref_sys",
    "geography_columns",
    "geometry_columns",
    "raster_columns",
    "raster_overviews",
    "topology",
    "layer",
}
POSTGIS_SYSTEM_SCHEMAS = {"tiger", "tiger_data", "topology"}


def include_object(object, name, type_, reflected, compare_to):
    if type_ == "table":
        schema = getattr(object, "schema", None)
        if schema in POSTGIS_SYSTEM_SCHEMAS or name in POSTGIS_SYSTEM_TABLES:
            return False
    return True


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_object=include_object,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = create_engine(
        _resolved_url,
        poolclass=pool.NullPool,
        connect_args=build_engine_connect_args(settings, _resolved_url),
        future=True,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_object=include_object,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
