from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class IncidentSourceOut(BaseModel):
    id: str
    source_organization: str
    external_ref: str
    source_url: Optional[str] = None
    source_publication_date: Optional[datetime] = None
    retrieval_timestamp: datetime
    official_verification_status: str
    summary: Optional[str] = None

    model_config = {"from_attributes": True}


class IncidentCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=255)
    hazard_type: str = Field(default="flood", max_length=64)
    mode: str = Field(default="active", pattern="^(active|historical|demo)$")
    status: str = Field(default="monitoring", max_length=64)
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    date_precision: str = Field(default="day")
    date_notes: Optional[str] = None
    country: str = Field(default="India", max_length=128)
    state: Optional[str] = Field(default=None, max_length=128)
    district: Optional[str] = Field(default=None, max_length=128)
    place_names: Optional[List[str]] = None
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lon: Optional[float] = Field(default=None, ge=-180, le=180)
    affected_area_geojson: Optional[Dict[str, Any]] = None
    description: Optional[str] = None
    severity: Optional[str] = None
    severity_evidence: Optional[str] = None
    is_demo: bool = False
    source_organization: Optional[str] = None
    source_url: Optional[str] = None
    official_verification_status: str = "unverified"


class IncidentUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=255)
    hazard_type: Optional[str] = Field(default=None, max_length=64)
    status: Optional[str] = Field(default=None, max_length=64)
    end_date: Optional[datetime] = None
    date_notes: Optional[str] = None
    state: Optional[str] = Field(default=None, max_length=128)
    district: Optional[str] = Field(default=None, max_length=128)
    place_names: Optional[List[str]] = None
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lon: Optional[float] = Field(default=None, ge=-180, le=180)
    affected_area_geojson: Optional[Dict[str, Any]] = None
    description: Optional[str] = None
    severity: Optional[str] = Field(default=None, max_length=64)
    severity_evidence: Optional[str] = None
    limitations: Optional[str] = None


class IncidentOut(BaseModel):
    id: str
    name: str
    hazard_type: str
    mode: str
    status: str
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    date_precision: str
    date_notes: Optional[str] = None
    country: str
    state: Optional[str] = None
    district: Optional[str] = None
    place_names: Optional[List[str]] = None
    centroid: Optional[List[float]] = None  # [lon, lat]
    bbox: Optional[List[float]] = None      # [minx, miny, maxx, maxy]
    description: Optional[str] = None
    severity: Optional[str] = None
    severity_evidence: Optional[str] = None
    is_demo: bool
    data_role: str
    analysis_status: str
    data_availability: Optional[Dict[str, Any]] = None
    confidence: Optional[float] = None
    limitations: Optional[str] = None
    provenance: Optional[Dict[str, Any]] = None
    version: int
    created_at: datetime
    updated_at: datetime
    sources: List[IncidentSourceOut] = []


class IncidentListResponse(BaseModel):
    items: List[IncidentOut]
    total: int
    page: int
    page_size: int


class IncidentSummaryStats(BaseModel):
    incident_id: str
    is_demo: bool
    data_role: str
    analysis_status: str
    flood_area_km2: Optional[float] = None
    flood_status: str = "Not analyzed"
    buildings_total: int = 0
    buildings_exposed: Optional[int] = None
    roads_total: int = 0
    roads_exposed: Optional[int] = None
    roads_blocked: int = 0
    bridges_total: int = 0
    bridges_blocked: int = 0
    settlements_total: int = 0
    settlements_isolated: Optional[int] = None
    hospitals_total: int = 0
    shelters_total: int = 0
    population_exposed: Optional[int] = None
    population_status: str = "Unavailable"
    population_methodology: Optional[str] = None
    active_missions: int = 0
    field_reports_count: int = 0
    last_updated: Optional[datetime] = None


class DataAvailabilityOut(BaseModel):
    incident_id: str
    is_demo: bool
    incident_record: str
    imagery_status: str
    analysis_status: str
    infrastructure_status: str
    population_status: str
    connectivity_status: str
    report_status: str
    notes: List[str] = []


class FeatureDetailOut(BaseModel):
    id: str
    feature_type: str
    incident_id: str
    name: str
    properties: Dict[str, Any]
    geometry: Optional[Dict[str, Any]] = None
    source_data: str
    data_role: str
    is_demo: bool
    confidence: Optional[float] = None
    timestamp: Optional[datetime] = None
    limitations: Optional[str] = None


class GeoJSONFeatureCollection(BaseModel):
    type: str = "FeatureCollection"
    layer: str
    incident_id: str
    is_demo: bool
    data_role: str
    status: str
    source_attribution: str
    features: List[Dict[str, Any]]


class AoiCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=255)
    geometry: Dict[str, Any]


class AoiOut(BaseModel):
    id: str
    incident_id: str
    name: str
    geometry: Dict[str, Any]
    area_km2: float
    source_data: str
    is_demo: bool
    created_at: datetime


class TimelineEventOut(BaseModel):
    id: str
    kind: str  # scene | job | field_report | alert | audit
    title: str
    subtitle: Optional[str] = None
    timestamp: datetime
    status: str
    is_demo: bool = False


class NotificationOut(BaseModel):
    id: str
    incident_id: Optional[str] = None
    target_role: str
    severity: str
    title: str
    message: str
    is_read: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class ProcessingJobOut(BaseModel):
    id: str
    incident_id: str
    job_type: str
    status: str
    progress_pct: int
    stage: str
    parameters: Optional[Dict[str, Any]] = None
    result_summary: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None
    pipeline_version: str
    is_demo: bool
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class AuditLogOut(BaseModel):
    id: str
    incident_id: Optional[str] = None
    actor_role: str
    action: str
    entity_type: str
    entity_id: Optional[str] = None
    details: Optional[Dict[str, Any]] = None
    created_at: datetime

    model_config = {"from_attributes": True}

