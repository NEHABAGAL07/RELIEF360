import uuid
from datetime import datetime, timezone
from typing import Optional
from geoalchemy2 import Geometry
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

JSONB_TYPE = JSONB().with_variant(JSON(), "sqlite")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class MonitoringStation(Base):
    """Hydrological river gauge or meteorological weather station (CWC / IMD / SDMA)."""

    __tablename__ = "monitoring_stations"
    __table_args__ = (
        CheckConstraint(
            "station_type IN ('river_gauge','weather_station','rain_gauge','aws')",
            name="ck_monitoring_stations_type",
        ),
        Index("ix_monitoring_stations_type_active", "station_type", "is_active"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    station_code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    station_type: Mapped[str] = mapped_column(String(32), nullable=False)
    source_agency: Mapped[str] = mapped_column(String(64), nullable=False)
    river_basin: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    admin_region_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("admin_regions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    geom: Mapped[object] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326, spatial_index=True), nullable=False
    )
    warning_level_m: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    danger_level_m: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    observations: Mapped[list["HydroWeatherObservation"]] = relationship(
        "HydroWeatherObservation",
        back_populates="station",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class HydroWeatherObservation(Base):
    """Time-series river water level, rainfall, temperature, and wind observations."""

    __tablename__ = "hydro_weather_observations"
    __table_args__ = (
        UniqueConstraint("station_id", "observed_at", name="uq_hydro_obs_station_time"),
        CheckConstraint(
            "rainfall_mm_24h IS NULL OR rainfall_mm_24h >= 0",
            name="ck_hydro_obs_rainfall_nonneg",
        ),
        CheckConstraint(
            "wind_speed_kmh IS NULL OR wind_speed_kmh >= 0",
            name="ck_hydro_obs_wind_nonneg",
        ),
        CheckConstraint(
            "humidity_pct IS NULL OR (humidity_pct >= 0 AND humidity_pct <= 100)",
            name="ck_hydro_obs_humidity_bounds",
        ),
        CheckConstraint(
            "alert_status IN ('normal','above_warning','above_danger','extreme')",
            name="ck_hydro_obs_alert_status",
        ),
        Index("ix_hydro_obs_station_time", "station_id", "observed_at"),
        Index("ix_hydro_obs_incident_time", "incident_id", "observed_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    station_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("monitoring_stations.id", ondelete="CASCADE"),
        nullable=False,
    )
    incident_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("disaster_incidents.id", ondelete="SET NULL"),
        nullable=True,
    )
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    water_level_m: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    discharge_cumecs: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    rainfall_mm_24h: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    temperature_c: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    wind_speed_kmh: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    humidity_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    alert_status: Mapped[str] = mapped_column(String(32), nullable=False, default="normal")
    raw_payload: Mapped[Optional[dict]] = mapped_column(JSONB_TYPE, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    station: Mapped["MonitoringStation"] = relationship(
        "MonitoringStation", back_populates="observations"
    )


class WeatherForecast(Base):
    """Regional meteorological forecast and early-warning advisories."""

    __tablename__ = "weather_forecasts"
    __table_args__ = (
        CheckConstraint(
            "forecast_for_end >= forecast_for_start",
            name="ck_weather_forecasts_window",
        ),
        CheckConstraint(
            "severity IN ('low','moderate','high','critical')",
            name="ck_weather_forecasts_severity",
        ),
        Index("ix_weather_forecasts_window", "forecast_for_start", "forecast_for_end"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    admin_region_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("admin_regions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    incident_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("disaster_incidents.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    issuer: Mapped[str] = mapped_column(String(128), nullable=False)
    forecast_for_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    forecast_for_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    rainfall_mm_expected: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    wind_speed_max_kmh: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    severity: Mapped[str] = mapped_column(String(32), nullable=False, default="moderate")
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    geom: Mapped[Optional[object]] = mapped_column(
        Geometry(geometry_type="GEOMETRY", srid=4326, spatial_index=True), nullable=True
    )
    raw_payload: Mapped[Optional[dict]] = mapped_column(JSONB_TYPE, nullable=True)
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
