from typing import Any, Dict, List, Optional
from fastapi import HTTPException, status
from pydantic import BaseModel, Field


def raise_http_for_value_error(exc: ValueError) -> None:
    msg = str(exc)
    code = status.HTTP_404_NOT_FOUND if "not found" in msg.lower() else status.HTTP_400_BAD_REQUEST
    raise HTTPException(status_code=code, detail=msg) from exc


class RouteComputeRequest(BaseModel):
    origin_settlement_id: str
    dest_settlement_id: str
    mission_id: Optional[str] = None


class PriorityWeightsRequest(BaseModel):
    weights: Optional[Dict[str, float]] = None


class ResourceCreateRequest(BaseModel):
    resource_type: str = Field(..., min_length=2, max_length=64)
    unit: str = Field(default="units", max_length=32)
    available_quantity: int = Field(..., ge=0)
    allocated_quantity: int = Field(default=0, ge=0)
    location_name: str = Field(..., min_length=2, max_length=255)


class ResourceAllocateRequest(BaseModel):
    resource_id: str
    quantity: int = Field(..., gt=0)
    target_settlement_id: Optional[str] = None
    mission_id: Optional[str] = None
    notes: Optional[str] = None


class ShelterStatusUpdateRequest(BaseModel):
    total_capacity: Optional[int] = Field(default=None, ge=0)
    current_occupancy: Optional[int] = Field(default=0, ge=0)
    water_supply_status: str = Field(default="unknown", pattern="^(available|limited|unavailable|unknown)$")
    medical_aid_available: bool = False
    power_backup: bool = False


class EvacuationCreateRequest(BaseModel):
    headcount: int = Field(default=1, ge=1)
    vulnerable_count: int = Field(default=0, ge=0)
    priority_level: str = Field(default="high", pattern="^(critical|high|moderate|low)$")
    settlement_id: Optional[str] = None
    shelter_asset_id: Optional[str] = None
    mission_id: Optional[str] = None
    masked_contact: Optional[str] = Field(default=None, max_length=64)
    vulnerability_tags: Optional[List[str]] = None
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lon: Optional[float] = Field(default=None, ge=-180, le=180)


class TeamCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=128)
    team_type: str = Field(default="NDRF/SDRF")
    capacity: Optional[int] = Field(default=None, ge=0)
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lon: Optional[float] = Field(default=None, ge=-180, le=180)


class TeamUpdateRequest(BaseModel):
    status: Optional[str] = Field(default=None, pattern="^(available|deployed|en_route|returning|offline)$")
    capacity: Optional[int] = Field(default=None, ge=0)
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lon: Optional[float] = Field(default=None, ge=-180, le=180)


class MissionCreateRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=255)
    target_settlement_id: Optional[str] = None
    assigned_team_id: Optional[str] = None
    priority_level: str = Field(default="high")
    notes: Optional[str] = None


class MissionUpdateRequest(BaseModel):
    status: Optional[str] = Field(default=None, pattern="^(planned|dispatched|active|rerouted|completed|cancelled)$")
    assigned_team_id: Optional[str] = None
    priority_level: Optional[str] = Field(default=None, pattern="^(critical|high|moderate|low)$")
    route_status: Optional[str] = None
    notes: Optional[str] = None


class FieldReportRequest(BaseModel):
    reporter_name: str = Field(..., min_length=2, max_length=128)
    report_type: str = Field(..., min_length=2, max_length=64)
    summary: str = Field(..., min_length=3, max_length=4000)
    target_feature_type: Optional[str] = None
    target_feature_id: Optional[str] = None
    operational_status: Optional[str] = None
    team_id: Optional[str] = None
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lon: Optional[float] = Field(default=None, ge=-180, le=180)
    attachments: Optional[List[Dict[str, Any]]] = None


class FieldReportUpdateRequest(BaseModel):
    verification_status: Optional[str] = Field(
        default=None, pattern="^(field_confirmed|official_verified|disputed|unverified|resolved)$"
    )
    summary: Optional[str] = Field(default=None, min_length=3, max_length=4000)
