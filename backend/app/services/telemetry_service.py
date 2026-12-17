"""Hydrological/weather telemetry and administrative geography service."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from geoalchemy2.shape import from_shape
from shapely.geometry import Point
from sqlalchemy.orm import Session

from app.repositories import GeographyRepository, TelemetryRepository, transactional
from app.services.geometry_utils import geom_to_centroid_lonlat


def register_monitoring_station(
    db: Session,
    *,
    name: str,
    station_type: str,
    provider: str,
    lon: float,
    lat: float,
    external_code: Optional[str] = None,
    river_basin: Optional[str] = None,
    warning_level_m: Optional[float] = None,
    danger_level_m: Optional[float] = None,
    admin_region_id: Optional[str] = None,
    is_demo: bool = False,
) -> Dict[str, Any]:
    repo = TelemetryRepository(db)
    geom = from_shape(Point(lon, lat), srid=4326)
    with transactional(db):
        stn = repo.upsert_station(
            name=name,
            station_type=station_type,
            provider=provider,
            geom=geom,
            external_code=external_code,
            admin_region_id=admin_region_id,
            river_basin=river_basin,
            warning_level_m=warning_level_m,
            danger_level_m=danger_level_m,
            is_demo=is_demo,
        )
    db.refresh(stn)
    return {
        "id": stn.id,
        "external_code": stn.external_code,
        "name": stn.name,
        "station_type": stn.station_type,
        "provider": stn.provider,
        "river_basin": stn.river_basin,
        "warning_level_m": stn.warning_level_m,
        "danger_level_m": stn.danger_level_m,
        "coordinates": geom_to_centroid_lonlat(stn.geom),
        "is_demo": stn.is_demo,
    }


def record_station_observation(
    db: Session,
    *,
    station_id: str,
    observed_at: Optional[datetime] = None,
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
) -> Dict[str, Any]:
    repo = TelemetryRepository(db)
    obs_ts = observed_at or datetime.now(timezone.utc)
    with transactional(db):
        obs = repo.record_observation(
            station_id=station_id,
            observed_at=obs_ts,
            incident_id=incident_id,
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
    db.refresh(obs)
    return {
        "id": obs.id,
        "station_id": obs.station_id,
        "incident_id": obs.incident_id,
        "observed_at": obs.observed_at.isoformat(),
        "water_level_m": obs.water_level_m,
        "rainfall_mm_24h": obs.rainfall_mm_24h,
        "alert_state": obs.alert_state,
        "is_demo": obs.is_demo,
    }


def list_nearby_stations(
    db: Session,
    *,
    lon: float,
    lat: float,
    radius_m: float = 50_000.0,
    station_type: Optional[str] = None,
    include_demo: bool = True,
    limit: int = 25,
) -> List[Dict[str, Any]]:
    rows = TelemetryRepository(db).find_stations_within_radius(
        lon=lon,
        lat=lat,
        radius_m=radius_m,
        station_type=station_type,
        include_demo=include_demo,
        limit=limit,
    )
    return [
        {
            "id": item["station"].id,
            "name": item["station"].name,
            "station_type": item["station"].station_type,
            "provider": item["station"].provider,
            "river_basin": item["station"].river_basin,
            "warning_level_m": item["station"].warning_level_m,
            "danger_level_m": item["station"].danger_level_m,
            "coordinates": geom_to_centroid_lonlat(item["station"].geom),
            "distance_km": item["distance_km"],
            "is_demo": item["station"].is_demo,
        }
        for item in rows
    ]


def lookup_admin_regions_for_point(
    db: Session, *, lon: float, lat: float
) -> List[Dict[str, Any]]:
    regions = GeographyRepository(db).find_regions_containing_point(lon, lat)
    return [
        {
            "id": reg.id,
            "name": reg.name,
            "admin_level": reg.admin_level,
            "iso_code": reg.iso_code,
            "lgd_code": reg.lgd_code,
            "parent_id": reg.parent_id,
        }
        for reg in regions
    ]
