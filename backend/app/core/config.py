from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_ROOT_DIR = _BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(_ROOT_DIR / ".env"), str(_BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "RELIEF360"
    app_env: str = "development"
    log_level: str = "INFO"
    secret_key: str = "dev-only-change-me"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Authoritative PostgreSQL 16 + PostGIS 3.4 database URL (loaded from .env / environment)
    database_url: str = "postgresql+psycopg2://relief360:relief360_dev_password@localhost:5432/relief360"
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_pool_timeout: int = 30
    db_pool_recycle: int = 1800
    db_connect_timeout: int = 5
    db_statement_timeout_ms: int = 30000
    db_echo: bool = False

    # Lightweight configurable role auth
    auth_required: bool = False
    operator_api_token: str = ""
    field_team_api_token: str = ""

    # Basemap provider (backend-configured; frontend never receives private keys)
    basemap_provider: str = "osm_dark"
    basemap_custom_url: str = ""
    basemap_attribution: str = ""
    terrain_tile_url: str = ""

    # Geocoding provider
    geocoding_provider: str = "nominatim"
    nominatim_base_url: str = "https://nominatim.openstreetmap.org"
    nominatim_user_agent: str = "RELIEF360/1.0 (disaster-intelligence-platform)"
    geocoding_rate_limit_seconds: float = 1.1

    # Satellite provider (Copernicus Data Space Ecosystem)
    satellite_provider: str = "cdse"
    cdse_client_id: str = ""
    cdse_client_secret: str = ""
    cdse_username: str = ""
    cdse_password: str = ""
    cdse_stac_url: str = "https://stac.dataspace.copernicus.eu/v1"
    cdse_odata_url: str = "https://catalogue.dataspace.copernicus.eu/odata/v1"

    # LLM provider (backend-only)
    llm_provider: str = "none"
    llm_api_key: str = ""
    llm_model: str = ""
    llm_base_url: str = ""

    # Disaster Watch connectors
    sachet_cap_feed_url: str = "https://sachet.ndma.gov.in/cap_public_website/FetchAllAlertDetails"
    imd_alerts_url: str = ""
    cwc_flood_url: str = ""
    gdacs_rss_url: str = "https://www.gdacs.org/xml/rss.xml"
    usgs_earthquake_url: str = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_week.geojson"
    news_api_key: str = ""
    news_provider: str = "none"

    # Population & DEM providers
    population_dataset_provider: str = "none"
    population_raster_path: str = ""
    dem_provider: str = "copernicus_dem_stac"
    dem_raster_path: str = ""

    # Storage, background sync, and security limits
    satellite_cache_dir: str = "data/satellite"
    watch_sync_enabled: bool = False
    watch_sync_interval_minutes: int = 15
    rate_limit_requests_per_minute: int = 1200
    max_upload_bytes: int = 10 * 1024 * 1024
    max_request_body_bytes: int = 16 * 1024 * 1024

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def normalized_database_url(self) -> str:
        """
        Normalize SQLAlchemy URL to synchronous psycopg2 driver used by the
        current SQLAlchemy 2 + GeoAlchemy2 + Alembic stack.
        """
        url = self.database_url
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+psycopg2://", 1)
        elif url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+psycopg2://", 1)
        elif url.startswith("postgresql+psycopg://"):
            url = url.replace("postgresql+psycopg://", "postgresql+psycopg2://", 1)
        elif url.startswith("postgresql+asyncpg://"):
            url = url.replace("postgresql+asyncpg://", "postgresql+psycopg2://", 1)
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
