"""Telemetry (CWC/IMD monitoring stations, observations) & admin region PostGIS API."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional
import uuid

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
    station_code: str = Field(..., min_length=2, max_length=64)
    name: str = Field(..., min_length=2, max_length=255)
    station_type: str = Field(..., pattern="^(river_gauge|weather_station|rain_gauge|aws)$")
    source_agency: str = Field(default="CWC", max_length=64)
    lon: float = Field(..., ge=-180, le=180)
    lat: float = Field(..., ge=-90, le=90)
    river_basin: Optional[str] = Field(default=None, max_length=128)
    warning_level_m: Optional[float] = None
    danger_level_m: Optional[float] = None
    admin_region_id: Optional[uuid.UUID] = None


class ObservationCreateRequest(BaseModel):
    observed_at: Optional[datetime] = None
    incident_id: Optional[str] = None
    water_level_m: Optional[float] = None
    discharge_cumecs: Optional[float] = None
    rainfall_mm_24h: Optional[float] = Field(default=None, ge=0)
    temperature_c: Optional[float] = None
    wind_speed_kmh: Optional[float] = Field(default=None, ge=0)
    humidity_pct: Optional[float] = Field(default=None, ge=0, le=100)
    alert_status: str = Field(default="normal", pattern="^(normal|above_warning|above_danger|extreme)$")
    raw_payload: Optional[Dict[str, Any]] = None


@router.get("/stations/nearby")
def list_nearby_stations(
    lon: float = Query(..., ge=-180, le=180),
    lat: float = Query(..., ge=-90, le=90),
    radius_km: float = Query(default=50.0, gt=0, le=1000.0),
    station_type: Optional[str] = Query(default=None),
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
        station_code=payload.station_code,
        name=payload.name,
        station_type=payload.station_type,
        source_agency=payload.source_agency,
        lon=payload.lon,
        lat=payload.lat,
        river_basin=payload.river_basin,
        warning_level_m=payload.warning_level_m,
        danger_level_m=payload.danger_level_m,
        admin_region_id=payload.admin_region_id,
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
        discharge_cumecs=payload.discharge_cumecs,
        rainfall_mm_24h=payload.rainfall_mm_24h,
        temperature_c=payload.temperature_c,
        wind_speed_kmh=payload.wind_speed_kmh,
        humidity_pct=payload.humidity_pct,
        alert_status=payload.alert_status,
        raw_payload=payload.raw_payload,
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
