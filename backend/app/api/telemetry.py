"""Telemetry (CWC/IMD monitoring stations, observations) & admin region PostGIS API."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import (
    UserRole,
    get_current_role,
    require_operator,
    require_operator_or_field_team,
)
from app.services import telemetry_service

router = APIRouter(prefix="/api/telemetry", tags=["telemetry-and-geography"])


class StationUpsertRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=255)
    station_type: str = Field(..., pattern="^(river_gauge|aws_weather|raingauge|tidal|radar)$")
    provider: str = Field(default="CWC", max_length=64)
    lon: float = Field(..., ge=-180, le=180)
    lat: float = Field(..., ge=-90, le=90)
    external_code: Optional[str] = Field(default=None, max_length=64)
    river_basin: Optional[str] = Field(default=None, max_length=128)
    warning_level_m: Optional[float] = None
    danger_level_m: Optional[float] = None
    admin_region_id: Optional[str] = None
    is_demo: bool = False


class ObservationCreateRequest(BaseModel):
    observed_at: Optional[datetime] = None
    incident_id: Optional[str] = None
    water_level_m: Optional[float] = None
    discharge_m3s: Optional[float] = None
    rainfall_mm_1h: Optional[float] = Field(default=None, ge=0)
    rainfall_mm_24h: Optional[float] = Field(default=None, ge=0)
    temperature_c: Optional[float] = None
    wind_speed_kmh: Optional[float] = Field(default=None, ge=0)
    pressure_hpa: Optional[float] = None
    alert_state: str = Field(default="normal", pattern="^(normal|watch|warning|danger|extreme)$")
    raw_payload: Optional[Dict[str, Any]] = None
    is_demo: bool = False


@router.get("/stations/nearby")
def list_nearby_stations(
    lon: float = Query(..., ge=-180, le=180),
    lat: float = Query(..., ge=-90, le=90),
    radius_km: float = Query(default=50.0, gt=0, le=1000.0),
    station_type: Optional[str] = Query(default=None),
    include_demo: bool = Query(default=True),
    limit: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
):
    try:
        return telemetry_service.list_nearby_stations(
            db,
            lon=lon,
            lat=lat,
            radius_m=radius_km * 1000.0,
            station_type=station_type,
            include_demo=include_demo,
            limit=limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/stations", status_code=status.HTTP_201_CREATED)
def register_station(
    payload: StationUpsertRequest,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator(role)
    return telemetry_service.register_monitoring_station(
        db,
        name=payload.name,
        station_type=payload.station_type,
        provider=payload.provider,
        lon=payload.lon,
        lat=payload.lat,
        external_code=payload.external_code,
        river_basin=payload.river_basin,
        warning_level_m=payload.warning_level_m,
        danger_level_m=payload.danger_level_m,
        admin_region_id=payload.admin_region_id,
        is_demo=payload.is_demo,
    )


@router.post("/stations/{station_id}/observations", status_code=status.HTTP_201_CREATED)
def record_observation(
    station_id: str,
    payload: ObservationCreateRequest,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator_or_field_team(role)
    return telemetry_service.record_station_observation(
        db,
        station_id=station_id,
        observed_at=payload.observed_at,
        incident_id=payload.incident_id,
        water_level_m=payload.water_level_m,
        discharge_m3s=payload.discharge_m3s,
        rainfall_mm_1h=payload.rainfall_mm_1h,
        rainfall_mm_24h=payload.rainfall_mm_24h,
        temperature_c=payload.temperature_c,
        wind_speed_kmh=payload.wind_speed_kmh,
        pressure_hpa=payload.pressure_hpa,
        alert_state=payload.alert_state,
        raw_payload=payload.raw_payload,
        is_demo=payload.is_demo,
    )


@router.get("/regions/lookup")
def lookup_admin_regions(
    lon: float = Query(..., ge=-180, le=180),
    lat: float = Query(..., ge=-90, le=90),
    db: Session = Depends(get_db),
):
    try:
        return telemetry_service.lookup_admin_regions_for_point(db, lon=lon, lat=lat)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
