from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class KpiCardOut(BaseModel):
    id: str
    label: str
    value: Optional[float] = None
    display_value: str
    unit: Optional[str] = None
    description: str
    trend: Optional[str] = None
    trend_direction: str = "unavailable"  # up | down | neutral | unavailable
    severity: str = "normal"  # critical | high | moderate | normal | unavailable
    status: str = "available"  # available | unavailable
    is_demo: bool = False
    detail_route: Optional[str] = None
    breakdown: Dict[str, Any] = Field(default_factory=dict)
    last_updated: Optional[datetime] = None


class SatelliteObservationSummary(BaseModel):
    available: bool = False
    last_observation_time: Optional[datetime] = None
    sensor: Optional[str] = None
    provider: Optional[str] = None
    scene_id: Optional[str] = None
    is_demo: bool = False
    notice: str


class NationalOverviewOut(BaseModel):
    last_updated: datetime
    data_scope: Dict[str, Any]
    kpis: List[KpiCardOut]
    severity_breakdown: Dict[str, int]
    last_satellite_observation: SatelliteObservationSummary


class IntelligenceItemOut(BaseModel):
    id: str
    category: str
    title: str
    location: str
    state: Optional[str] = None
    district: Optional[str] = None
    incident_id: Optional[str] = None
    coordinates: Optional[List[float]] = None  # [lon, lat]
    bbox: Optional[List[float]] = None
    disaster_type: str
    severity: str
    risk_score: Optional[float] = None
    reason: str
    data_source: str
    last_updated: Optional[datetime] = None
    suggested_action: str
    epistemic_class: str  # verified_observation | model_prediction | rule_based_recommendation | unverified_report
    is_demo: bool = False


class CriticalIntelligenceOut(BaseModel):
    generated_at: datetime
    methodology: str
    total_items: int
    epistemic_counts: Dict[str, int]
    items: List[IntelligenceItemOut]


class ActivityEventOut(BaseModel):
    id: str
    activity_type: str
    description: str
    timestamp: datetime
    location: str
    category: str
    severity: str
    source: str
    verification_status: str
    incident_id: Optional[str] = None
    coordinates: Optional[List[float]] = None
    is_demo: bool = False


class ActivityFeedOut(BaseModel):
    generated_at: datetime
    total: int
    events: List[ActivityEventOut]


class RescueTeamSnapshotOut(BaseModel):
    id: str
    incident_id: str
    name: str
    team_type: str
    status: str
    capacity: Optional[int] = None
    last_reported_coords: Optional[List[float]] = None
    last_reported_at: Optional[datetime] = None
    gps_mode: str = "last_reported_snapshot"
    is_demo: bool = False


class OperationsStatusOut(BaseModel):
    generated_at: datetime
    has_demo_data: bool = False
    rescue_teams: Dict[str, Any]
    hospitals: Dict[str, Any]
    relief_shelters: Dict[str, Any]
    resources: Dict[str, Any]
    rescue_requests: Dict[str, Any]


class SituationReportOut(BaseModel):
    id: Optional[str] = None
    incident_id: Optional[str] = None
    title: str
    report_status: str  # DRAFT | REVIEWED | SNAPSHOT
    report_kind: str
    generated_at: datetime
    reviewed_by: Optional[str] = None
    generation_mode: str
    is_demo: bool = False
    narrative_summary: str
    sections: Dict[str, Any]
    epistemic_summary: Dict[str, int]
    limitations: List[str]


class SituationReportGenerateRequest(BaseModel):
    incident_id: Optional[str] = None
    include_demo: bool = True


class SituationReportReviewRequest(BaseModel):
    reviewed_by: str = Field(..., min_length=2, max_length=128)
