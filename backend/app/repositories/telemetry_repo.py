"""Telemetry repository for monitoring stations, hydro/weather observations, and forecasts."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.incident import new_id
from app.models.telemetry import HydroWeatherObservation, MonitoringStation, WeatherForecast
from app.repositories.base import BaseRepository
from app.services.spatial_queries import (
    geography_distance_m,
    knn_distance_order,
    point_4326,
    within_distance_m,
)


class TelemetryRepository(BaseRepository[MonitoringStation]):
    """Data access layer for CWC/IMD monitoring stations, observations, and forecasts."""

    model = MonitoringStation

    def __init__(self, db: Session) -> None:
        super().__init__(db)

    def get_station_by_external_code(self, external_code: str, provider: str) -> Optional[MonitoringStation]:
        return self.db.execute(
            select(MonitoringStation).where(
                MonitoringStation.external_code == external_code,
                MonitoringStation.provider == provider,
            )
        ).scalars().first()

    def upsert_station(
        self,
        name: str,
        station_type: str,
        provider: str,
        geom: Any,
        external_code: Optional[str] = None,
        admin_region_id: Optional[str] = None,
        river_basin: Optional[str] = None,
        warning_level_m: Optional[float] = None,
        danger_level_m: Optional[float] = None,
        metadata_json: Optional[Dict[str, Any]] = None,
        is_active: bool = True,
        is_demo: bool = False,
    ) -> MonitoringStation:
        existing = (
            self.get_station_by_external_code(external_code, provider)
            if external_code
            else None
        )
        if existing:
            existing.name = name
            existing.station_type = station_type
            existing.geom = geom
            existing.admin_region_id = admin_region_id or existing.admin_region_id
            existing.river_basin = river_basin or existing.river_basin
            existing.warning_level_m = warning_level_m
            existing.danger_level_m = danger_level_m
            existing.is_active = is_active
            existing.is_demo = is_demo
            if metadata_json is not None:
                existing.metadata_json = metadata_json
            existing.updated_at = datetime.now(timezone.utc)
            return existing

        station = MonitoringStation(
            id=new_id("stn"),
            external_code=external_code,
            name=name,
            station_type=station_type,
            provider=provider,
            admin_region_id=admin_region_id,
            river_basin=river_basin,
            geom=geom,
            warning_level_m=warning_level_m,
            danger_level_m=danger_level_m,
            is_active=is_active,
            is_demo=is_demo,
            metadata_json=metadata_json or {},
        )
        self.db.add(station)
        return station

    def find_stations_within_radius(
        self,
        lon: float,
        lat: float,
        radius_m: float = 50_000.0,
        station_type: Optional[str] = None,
        include_demo: bool = True,
        limit: int = 25,
    ) -> List[Dict[str, Any]]:
        """PostGIS geography proximity + GiST KNN search for nearby hydro/weather stations."""
        target = point_4326(lon, lat)
        dist_col = geography_distance_m(MonitoringStation.geom, target).label("distance_m")
        stmt = (
            select(MonitoringStation, dist_col)
            .where(
                MonitoringStation.is_active.is_(True),
                within_distance_m(MonitoringStation.geom, target, radius_m),
            )
            .order_by(knn_distance_order(MonitoringStation.geom, lon, lat))
            .limit(limit)
        )
        if station_type:
            stmt = stmt.where(MonitoringStation.station_type == station_type)
        if not include_demo:
            stmt = stmt.where(MonitoringStation.is_demo.is_(False))

        rows = self.db.execute(stmt).all()
        return [
            {
                "station": stn,
                "distance_km": round(float(d_m) / 1000.0, 2) if d_m is not None else None,
            }
            for stn, d_m in rows
        ]

    # --- Observations ---
    def record_observation(
        self,
        station_id: str,
        observed_at: datetime,
        incident_id: Optional[str] = None,
        water_level_m: Optional[float] = None,
        discharge_m3s: Optional[float] = None,
        rainfall_mm_1h: Optional[float] = None,
        rainfall_mm_24h: Optional[float] = None,
        temperature_c: Optional[float] = None,
        wind_speed_kmh: Optional[float] = None,
        pressure_hpa: Optional[float] = None,
        alert_state: str = "normal",
        raw_payload: Optional[Dict[str, Any]] = None,
        is_demo: bool = False,
    ) -> HydroWeatherObservation:
        obs = HydroWeatherObservation(
            id=new_id("obs"),
            station_id=station_id,
            incident_id=incident_id,
            observed_at=observed_at,
            water_level_m=water_level_m,
            discharge_m3s=discharge_m3s,
            rainfall_mm_1h=rainfall_mm_1h,
            rainfall_mm_24h=rainfall_mm_24h,
            temperature_c=temperature_c,
            wind_speed_kmh=wind_speed_kmh,
            pressure_hpa=pressure_hpa,
            alert_state=alert_state,
            raw_payload=raw_payload,
            is_demo=is_demo,
        )
        self.db.add(obs)
        return obs

    def list_latest_observations(
        self,
        station_id: Optional[str] = None,
        incident_id: Optional[str] = None,
        limit: int = 50,
    ) -> List[HydroWeatherObservation]:
        stmt = select(HydroWeatherObservation).order_by(desc(HydroWeatherObservation.observed_at))
        if station_id:
            stmt = stmt.where(HydroWeatherObservation.station_id == station_id)
        if incident_id:
            stmt = stmt.where(HydroWeatherObservation.incident_id == incident_id)
        return list(self.db.execute(stmt.limit(limit)).scalars().all())

    # --- Forecasts ---
    def record_forecast(
        self,
        provider: str,
        issued_at: datetime,
        valid_from: datetime,
        valid_to: datetime,
        incident_id: Optional[str] = None,
        admin_region_id: Optional[str] = None,
        forecast_geom: Any = None,
        rainfall_expected_mm: Optional[float] = None,
        wind_gust_kmh: Optional[float] = None,
        severity_outlook: Optional[str] = None,
        summary: Optional[str] = None,
        raw_payload: Optional[Dict[str, Any]] = None,
        is_demo: bool = False,
    ) -> WeatherForecast:
        fc = WeatherForecast(
            id=new_id("wfc"),
            incident_id=incident_id,
            admin_region_id=admin_region_id,
            provider=provider,
            issued_at=issued_at,
            valid_from=valid_from,
            valid_to=valid_to,
            geom=forecast_geom,
            rainfall_expected_mm=rainfall_expected_mm,
            wind_gust_kmh=wind_gust_kmh,
            severity_outlook=severity_outlook,
            summary=summary,
            raw_payload=raw_payload,
            is_demo=is_demo,
        )
        self.db.add(fc)
        return fc

    def list_active_forecasts(
        self,
        incident_id: Optional[str] = None,
        as_of: Optional[datetime] = None,
        limit: int = 25,
    ) -> List[WeatherForecast]:
        ref_now = as_of or datetime.now(timezone.utc)
        stmt = (
            select(WeatherForecast)
            .where(WeatherForecast.valid_to >= ref_now)
            .order_by(desc(WeatherForecast.issued_at))
        )
        if incident_id:
            stmt = stmt.where(WeatherForecast.incident_id == incident_id)
        return list(self.db.execute(stmt.limit(limit)).scalars().all())
