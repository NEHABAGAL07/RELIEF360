"""Hydrological/weather telemetry and administrative geography service."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import uuid

from geoalchemy2.shape import from_shape
from shapely.geometry import Point
from sqlalchemy.orm import Session

from app.repositories import GeographyRepository, TelemetryRepository, transactional
from app.services.geometry_utils import geom_to_centroid_lonlat


def register_monitoring_station(
    db: Session,
    *,
    station_code: str,
    name: str,
    station_type: str,
    source_agency: str,
    lon: float,
    lat: float,
    river_basin: Optional[str] = None,
    warning_level_m: Optional[float] = None,
    danger_level_m: Optional[float] = None,
    admin_region_id: Optional[uuid.UUID] = None,
) -> Dict[str, Any]:
    repo = TelemetryRepository(db)
    geom = from_shape(Point(lon, lat), srid=4326)
    with transactional(db):
        stn = repo.upsert_station(
            station_code=station_code,
            name=name,
            station_type=station_type,
            source_agency=source_agency,
            geom=geom,
            admin_region_id=admin_region_id,
            river_basin=river_basin,
            warning_level_m=warning_level_m,
            danger_level_m=danger_level_m,
        )
    db.refresh(stn)
    return {
        "id": str(stn.id),
        "station_code": stn.station_code,
        "name": stn.name,
        "station_type": stn.station_type,
        "source_agency": stn.source_agency,
        "river_basin": stn.river_basin,
        "warning_level_m": stn.warning_level_m,
        "danger_level_m": stn.danger_level_m,
        "coordinates": geom_to_centroid_lonlat(stn.geom),
    }


def record_station_observation(
    db: Session,
    *,
    station_id: uuid.UUID | str,
    observed_at: Optional[datetime] = None,
    incident_id: Optional[str] = None,
    water_level_m: Optional[float] = None,
    discharge_cumecs: Optional[float] = None,
    rainfall_mm_24h: Optional[float] = None,
    temperature_c: Optional[float] = None,
    wind_speed_kmh: Optional[float] = None,
    humidity_pct: Optional[float] = None,
    alert_status: str = "normal",
    raw_payload: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    repo = TelemetryRepository(db)
    obs_ts = observed_at or datetime.now(timezone.utc)
    st_uuid = uuid.UUID(str(station_id)) if not isinstance(station_id, uuid.UUID) else station_id
    with transactional(db):
        obs = repo.record_observation(
            station_id=st_uuid,
            observed_at=obs_ts,
            incident_id=incident_id,
            water_level_m=water_level_m,
            discharge_cumecs=discharge_cumecs,
            rainfall_mm_24h=rainfall_mm_24h,
            temperature_c=temperature_c,
            wind_speed_kmh=wind_speed_kmh,
            humidity_pct=humidity_pct,
            alert_status=alert_status,
            raw_payload=raw_payload,
        )
    db.refresh(obs)
    return {
        "id": str(obs.id),
        "station_id": str(obs.station_id),
        "incident_id": obs.incident_id,
        "observed_at": obs.observed_at.isoformat(),
        "water_level_m": obs.water_level_m,
        "rainfall_mm_24h": obs.rainfall_mm_24h,
        "alert_status": obs.alert_status,
    }


def list_nearby_stations(
    db: Session,
    *,
    lon: float,
    lat: float,
    radius_m: float = 50_000.0,
    station_type: Optional[str] = None,
    limit: int = 25,
) -> List[Dict[str, Any]]:
    rows = TelemetryRepository(db).find_stations_within_radius(
        lon=lon,
        lat=lat,
        radius_m=radius_m,
        station_type=station_type,
        limit=limit,
    )
    return [
        {
            "id": str(item["station"].id),
            "station_code": item["station"].station_code,
            "name": item["station"].name,
            "station_type": item["station"].station_type,
            "source_agency": item["station"].source_agency,
            "river_basin": item["station"].river_basin,
            "warning_level_m": item["station"].warning_level_m,
            "danger_level_m": item["station"].danger_level_m,
            "coordinates": geom_to_centroid_lonlat(item["station"].geom),
            "distance_km": item["distance_km"],
        }
        for item in rows
    ]


def lookup_admin_regions_for_point(
    db: Session, *, lon: float, lat: float
) -> List[Dict[str, Any]]:
    regions = GeographyRepository(db).find_regions_containing_point(lon, lat)
    return [
        {
            "id": str(reg.id),
            "name": reg.name,
            "region_level": reg.region_level,
            "country_code": reg.country_code,
            "lgd_code": reg.lgd_code,
            "parent_id": str(reg.parent_id) if reg.parent_id else None,
        }
        for reg in regions
    ]
