from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import UserRole, get_current_role, require_operator, require_operator_or_field_team
from app.repositories import OperationsRepository
from app.services import (
    connectivity_service,
    field_report_service,
    infrastructure_service,
    mission_service,
    priority_service,
    resource_service,
    route_service,
)

router = APIRouter(prefix="/api/incidents/{incident_id}", tags=["rescue-operations"])


def _raise_http_for_value_error(exc: ValueError) -> None:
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
    capacity: Optional[int] = Field(default=None, ge=0)
    current_occupancy: int = Field(default=0, ge=0)
    status: str = Field(default="open", pattern="^(open|full|closed|damaged|evacuated)$")
    water_available: Optional[bool] = None
    medical_aid_available: Optional[bool] = None
    power_backup: Optional[bool] = None
    notes: Optional[str] = None


class EvacuationCreateRequest(BaseModel):
    people_count: int = Field(default=1, ge=1)
    vulnerable_count: int = Field(default=0, ge=0)
    medical_urgency: str = Field(default="medium", pattern="^(critical|high|medium|low)$")
    settlement_id: Optional[str] = None
    requester_name: Optional[str] = Field(default=None, max_length=128)
    contact_info: Optional[str] = Field(default=None, max_length=128)
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lon: Optional[float] = Field(default=None, ge=-180, le=180)
    notes: Optional[str] = Field(default=None, max_length=2000)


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


@router.get("/connectivity")
def get_connectivity(incident_id: str, db: Session = Depends(get_db)):
    conn = OperationsRepository(db).get_latest_connectivity(incident_id)
    if not conn:
        return {"status": "not_analyzed", "incident_id": incident_id}
    return {
        "id": conn.id,
        "status": "completed",
        "incident_id": conn.incident_id,
        "total_settlements": conn.total_settlements,
        "isolated_settlements": conn.isolated_settlements,
        "reachable_hospitals": conn.reachable_hospitals,
        "reachable_shelters": conn.reachable_shelters,
        "graph_version": conn.graph_version,
        "algorithm_version": conn.algorithm_version,
        "details": conn.details,
        "is_demo": conn.is_demo,
        "computed_at": conn.computed_at.isoformat(),
    }


@router.post("/connectivity/recompute")
def recompute_connectivity(
    incident_id: str,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator(role)
    conn = connectivity_service.recompute_connectivity(db, incident_id)
    if not conn:
        raise HTTPException(status_code=404, detail="Incident not found.")
    return {
        "id": conn.id,
        "total_settlements": conn.total_settlements,
        "isolated_settlements": conn.isolated_settlements,
        "reachable_hospitals": conn.reachable_hospitals,
        "reachable_shelters": conn.reachable_shelters,
        "details": conn.details,
    }


@router.get("/routes")
def list_routes(incident_id: str, db: Session = Depends(get_db)):
    return route_service.list_routes(db, incident_id)


@router.post("/routes/compute")
def compute_route(
    incident_id: str,
    payload: RouteComputeRequest,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator(role)
    try:
        return route_service.compute_and_save_route(
            db,
            incident_id,
            payload.origin_settlement_id,
            payload.dest_settlement_id,
            mission_id=payload.mission_id,
            actor_role=role.value,
        )
    except ValueError as exc:
        _raise_http_for_value_error(exc)


@router.get("/priority")
def list_priority(incident_id: str, db: Session = Depends(get_db)):
    return priority_service.list_priority_assessments(db, incident_id)


@router.post("/priority/compute")
def compute_priority(
    incident_id: str,
    payload: Optional[PriorityWeightsRequest] = None,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator(role)
    try:
        return priority_service.compute_priority_scores(
            db, incident_id, weights=payload.weights if payload else None
        )
    except ValueError as exc:
        _raise_http_for_value_error(exc)


@router.get("/resources")
def list_resources(incident_id: str, db: Session = Depends(get_db)):
    return resource_service.list_resources(db, incident_id)


@router.post("/resources", status_code=status.HTTP_201_CREATED)
def add_resource(
    incident_id: str,
    payload: ResourceCreateRequest,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator(role)
    try:
        return resource_service.upsert_resource(
            db,
            incident_id,
            payload.resource_type,
            payload.unit,
            payload.available_quantity,
            payload.allocated_quantity,
            payload.location_name,
            actor_role=role.value,
        )
    except ValueError as exc:
        _raise_http_for_value_error(exc)


@router.get("/resources/recommendations")
def resource_recommendations(incident_id: str, db: Session = Depends(get_db)):
    return resource_service.recommend_allocations(db, incident_id)


@router.post("/resources/allocate")
def allocate_resource(
    incident_id: str,
    payload: ResourceAllocateRequest,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator(role)
    try:
        return resource_service.allocate_resource(
            db,
            incident_id=incident_id,
            resource_id=payload.resource_id,
            quantity=payload.quantity,
            target_settlement_id=payload.target_settlement_id,
            mission_id=payload.mission_id,
            notes=payload.notes,
            actor_role=role.value,
        )
    except ValueError as exc:
        msg = str(exc)
        raise HTTPException(status_code=404 if "not found" in msg.lower() else 400, detail=msg) from exc


@router.get("/resources/allocations")
def list_resource_allocations(
    incident_id: str,
    status_filter: Optional[str] = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    return resource_service.list_resource_allocations(
        db, incident_id, status=status_filter, limit=limit
    )


@router.get("/shelters")
def list_shelter_statuses(incident_id: str, db: Session = Depends(get_db)):
    return resource_service.list_shelter_statuses(db, incident_id)


@router.get("/shelters/nearby")
def find_nearby_shelters(
    incident_id: str,
    lon: float = Query(..., ge=-180, le=180),
    lat: float = Query(..., ge=-90, le=90),
    radius_km: float = Query(default=25.0, gt=0, le=500.0),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    try:
        return infrastructure_service.find_nearby_shelters(
            db,
            incident_id=incident_id,
            lon=lon,
            lat=lat,
            radius_m=radius_km * 1000.0,
            limit=limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/shelters/{asset_id}/status")
def update_shelter_status(
    incident_id: str,
    asset_id: str,
    payload: ShelterStatusUpdateRequest,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator_or_field_team(role)
    try:
        return resource_service.upsert_shelter_status(
            db,
            incident_id=incident_id,
            asset_id=asset_id,
            capacity=payload.capacity,
            current_occupancy=payload.current_occupancy,
            status=payload.status,
            water_available=payload.water_available,
            medical_aid_available=payload.medical_aid_available,
            power_backup=payload.power_backup,
            notes=payload.notes,
            actor_role=role.value,
        )
    except ValueError as exc:
        _raise_http_for_value_error(exc)


@router.get("/evacuations")
def list_evacuation_requests(
    incident_id: str,
    status_filter: Optional[str] = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    return resource_service.list_evacuation_requests(
        db, incident_id, status=status_filter, limit=limit
    )


@router.post("/evacuations", status_code=status.HTTP_201_CREATED)
def create_evacuation_request(
    incident_id: str,
    payload: EvacuationCreateRequest,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator_or_field_team(role)
    try:
        return resource_service.create_evacuation_request(
            db,
            incident_id=incident_id,
            people_count=payload.people_count,
            vulnerable_count=payload.vulnerable_count,
            medical_urgency=payload.medical_urgency,
            settlement_id=payload.settlement_id,
            requester_name=payload.requester_name,
            contact_info=payload.contact_info,
            lat=payload.lat,
            lon=payload.lon,
            notes=payload.notes,
            actor_role=role.value,
        )
    except ValueError as exc:
        _raise_http_for_value_error(exc)


@router.get("/teams")
def list_teams(incident_id: str, db: Session = Depends(get_db)):
    return mission_service.list_teams(db, incident_id)


@router.post("/teams", status_code=status.HTTP_201_CREATED)
def create_team(
    incident_id: str,
    payload: TeamCreateRequest,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator(role)
    try:
        return mission_service.create_team(
            db, incident_id, payload.name, payload.team_type, payload.capacity, payload.lat, payload.lon, role.value
        )
    except ValueError as exc:
        _raise_http_for_value_error(exc)


@router.patch("/teams/{team_id}")
def update_team(
    incident_id: str,
    team_id: str,
    payload: TeamUpdateRequest,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator_or_field_team(role)
    updated = mission_service.update_team(
        db,
        incident_id=incident_id,
        team_id=team_id,
        status=payload.status,
        capacity=payload.capacity,
        lat=payload.lat,
        lon=payload.lon,
        actor_role=role.value,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Rescue team not found.")
    return updated


@router.get("/missions")
def list_missions(incident_id: str, db: Session = Depends(get_db)):
    return mission_service.list_missions(db, incident_id)


@router.post("/missions", status_code=status.HTTP_201_CREATED)
def create_mission(
    incident_id: str,
    payload: MissionCreateRequest,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator(role)
    try:
        return mission_service.create_mission(
            db,
            incident_id,
            payload.title,
            payload.target_settlement_id,
            payload.assigned_team_id,
            payload.priority_level,
            payload.notes,
            role.value,
        )
    except ValueError as exc:
        _raise_http_for_value_error(exc)


@router.patch("/missions/{mission_id}")
def update_mission(
    incident_id: str,
    mission_id: str,
    payload: MissionUpdateRequest,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator_or_field_team(role)
    updated = mission_service.update_mission(
        db,
        incident_id=incident_id,
        mission_id=mission_id,
        status=payload.status,
        assigned_team_id=payload.assigned_team_id,
        priority_level=payload.priority_level,
        route_status=payload.route_status,
        notes=payload.notes,
        actor_role=role.value,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Rescue mission not found.")
    return updated


@router.get("/field-reports")
def list_field_reports(incident_id: str, db: Session = Depends(get_db)):
    return field_report_service.list_field_reports(db, incident_id)


@router.post("/field-reports", status_code=status.HTTP_201_CREATED)
def submit_field_report(
    incident_id: str,
    payload: FieldReportRequest,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator_or_field_team(role)
    try:
        return field_report_service.submit_field_report_and_reroute(
            db,
            incident_id,
            reporter_name=payload.reporter_name,
            report_type=payload.report_type,
            summary=payload.summary,
            target_feature_type=payload.target_feature_type,
            target_feature_id=payload.target_feature_id,
            operational_status=payload.operational_status,
            team_id=payload.team_id,
            lat=payload.lat,
            lon=payload.lon,
            attachments=payload.attachments,
            actor_role=role.value,
        )
    except ValueError as exc:
        _raise_http_for_value_error(exc)


@router.patch("/field-reports/{report_id}")
def update_field_report(
    incident_id: str,
    report_id: str,
    payload: FieldReportUpdateRequest,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator(role)
    updated = field_report_service.update_field_report(
        db,
        incident_id=incident_id,
        report_id=report_id,
        verification_status=payload.verification_status,
        summary=payload.summary,
        actor_role=role.value,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Field report not found.")
    return updated
