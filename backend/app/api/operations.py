from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.operations_missions import missions_router
from app.api.operations_schemas import (
    EvacuationCreateRequest,
    FieldReportRequest,
    FieldReportUpdateRequest,
    MissionCreateRequest,
    MissionUpdateRequest,
    PriorityWeightsRequest,
    ResourceAllocateRequest,
    ResourceCreateRequest,
    RouteComputeRequest,
    ShelterStatusUpdateRequest,
    TeamCreateRequest,
    TeamUpdateRequest,
    raise_http_for_value_error as _raise_http_for_value_error,
)
from app.core.database import get_db
from app.core.security import (
    UserRole,
    get_current_role,
    require_operator,
    require_operator_or_field_team,
)
from app.repositories import OperationsRepository
from app.services import (
    connectivity_service,
    infrastructure_service,
    priority_service,
    resource_service,
    route_service,
)

router = APIRouter(prefix="/api/incidents/{incident_id}", tags=["rescue-operations"])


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
            total_capacity=payload.total_capacity,
            current_occupancy=payload.current_occupancy,
            water_supply_status=payload.water_supply_status,
            medical_aid_available=payload.medical_aid_available,
            power_backup=payload.power_backup,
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
            headcount=payload.headcount,
            vulnerable_count=payload.vulnerable_count,
            priority_level=payload.priority_level,
            settlement_id=payload.settlement_id,
            shelter_asset_id=payload.shelter_asset_id,
            mission_id=payload.mission_id,
            masked_contact=payload.masked_contact,
            vulnerability_tags=payload.vulnerability_tags,
            lat=payload.lat,
            lon=payload.lon,
            actor_role=role.value,
        )
    except ValueError as exc:
        _raise_http_for_value_error(exc)


router.include_router(missions_router)

__all__ = [
    "EvacuationCreateRequest",
    "FieldReportRequest",
    "FieldReportUpdateRequest",
    "MissionCreateRequest",
    "MissionUpdateRequest",
    "PriorityWeightsRequest",
    "ResourceAllocateRequest",
    "ResourceCreateRequest",
    "RouteComputeRequest",
    "ShelterStatusUpdateRequest",
    "TeamCreateRequest",
    "TeamUpdateRequest",
    "router",
]
