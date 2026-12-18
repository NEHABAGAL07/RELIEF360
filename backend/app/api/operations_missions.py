from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.operations_schemas import (
    FieldReportRequest,
    FieldReportUpdateRequest,
    MissionCreateRequest,
    MissionUpdateRequest,
    TeamCreateRequest,
    TeamUpdateRequest,
    raise_http_for_value_error,
)
from app.core.database import get_db
from app.core.security import (
    UserRole,
    get_current_role,
    require_operator,
    require_operator_or_field_team,
)
from app.services import field_report_service, mission_service

missions_router = APIRouter()


@missions_router.get("/teams")
def list_teams(incident_id: str, db: Session = Depends(get_db)):
    return mission_service.list_teams(db, incident_id)


@missions_router.post("/teams", status_code=status.HTTP_201_CREATED)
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
        raise_http_for_value_error(exc)


@missions_router.patch("/teams/{team_id}")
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


@missions_router.get("/missions")
def list_missions(incident_id: str, db: Session = Depends(get_db)):
    return mission_service.list_missions(db, incident_id)


@missions_router.post("/missions", status_code=status.HTTP_201_CREATED)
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
        raise_http_for_value_error(exc)


@missions_router.patch("/missions/{mission_id}")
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


@missions_router.get("/field-reports")
def list_field_reports(incident_id: str, db: Session = Depends(get_db)):
    return field_report_service.list_field_reports(db, incident_id)


@missions_router.post("/field-reports", status_code=status.HTTP_201_CREATED)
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
        raise_http_for_value_error(exc)


@missions_router.patch("/field-reports/{report_id}")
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
