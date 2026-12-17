from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import UserRole, get_current_role, require_operator
from app.schemas.incident import (
    AoiCreate,
    AoiOut,
    DataAvailabilityOut,
    FeatureDetailOut,
    GeoJSONFeatureCollection,
    IncidentCreate,
    IncidentListResponse,
    IncidentOut,
    IncidentSummaryStats,
    NotificationOut,
    TimelineEventOut,
)
from app.seeds.demo_seed import seed_demo_incident
from app.services import incident_service

router = APIRouter(prefix="/api/incidents", tags=["incidents"])


@router.get("", response_model=IncidentListResponse)
def list_incidents(
    q: Optional[str] = Query(default=None, max_length=200),
    hazard: Optional[str] = Query(default=None),
    mode: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    state: Optional[str] = Query(default=None),
    start_date: Optional[datetime] = Query(default=None),
    end_date: Optional[datetime] = Query(default=None),
    bbox: Optional[str] = Query(default=None, description="minx,miny,maxx,maxy"),
    sort: str = Query(default="updated_desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    try:
        return incident_service.list_incidents(
            db=db,
            q=q,
            hazard=hazard,
            mode=mode,
            status=status_filter,
            state=state,
            start_date=start_date,
            end_date=end_date,
            bbox=bbox,
            sort=sort,
            page=page,
            page_size=page_size,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("", response_model=IncidentOut, status_code=status.HTTP_201_CREATED)
def create_incident(
    payload: IncidentCreate,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator(role)
    return incident_service.create_incident(db=db, payload=payload, actor_role=role.value)


@router.post("/demo/seed")
def trigger_demo_seed(
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator(role)
    created = seed_demo_incident(db)
    return {"seeded": created, "incident_id": "inc_demo_assam_2024"}


@router.get("/{incident_id}", response_model=IncidentOut)
def get_incident(incident_id: str, db: Session = Depends(get_db)):
    inc = incident_service.get_incident(db, incident_id)
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found.")
    return inc


@router.get("/{incident_id}/summary", response_model=IncidentSummaryStats)
def get_incident_summary(incident_id: str, db: Session = Depends(get_db)):
    summary = incident_service.get_incident_summary_stats(db, incident_id)
    if not summary:
        raise HTTPException(status_code=404, detail="Incident not found.")
    return summary


@router.get("/{incident_id}/data-availability", response_model=DataAvailabilityOut)
def get_incident_data_availability(incident_id: str, db: Session = Depends(get_db)):
    avail = incident_service.get_data_availability(db, incident_id)
    if not avail:
        raise HTTPException(status_code=404, detail="Incident not found.")
    return avail


@router.get("/{incident_id}/layers/{layer_name}", response_model=GeoJSONFeatureCollection)
def get_incident_layer(
    incident_id: str,
    layer_name: str,
    bbox: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    try:
        layer = incident_service.get_layer_geojson(db, incident_id, layer_name, bbox=bbox)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not layer:
        raise HTTPException(status_code=404, detail="Incident not found.")
    return layer


@router.get("/{incident_id}/features/{feature_type}/{feature_id}", response_model=FeatureDetailOut)
def get_incident_feature(
    incident_id: str,
    feature_type: str,
    feature_id: str,
    db: Session = Depends(get_db),
):
    detail = incident_service.get_feature_detail(db, incident_id, feature_type, feature_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Feature not found.")
    return detail


@router.get("/{incident_id}/aois", response_model=list[AoiOut])
def list_incident_aois(incident_id: str, db: Session = Depends(get_db)):
    return incident_service.list_aois(db, incident_id)


@router.post("/{incident_id}/aois", response_model=AoiOut, status_code=status.HTTP_201_CREATED)
def create_incident_aoi(
    incident_id: str,
    payload: AoiCreate,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator(role)
    aoi = incident_service.create_aoi(db, incident_id, payload, actor_role=role.value)
    if not aoi:
        raise HTTPException(status_code=404, detail="Incident not found.")
    return aoi


@router.get("/{incident_id}/timeline", response_model=list[TimelineEventOut])
def get_incident_timeline(incident_id: str, db: Session = Depends(get_db)):
    tl = incident_service.get_incident_timeline(db, incident_id)
    if tl is None:
        raise HTTPException(status_code=404, detail="Incident not found.")
    return tl


@router.get("/{incident_id}/notifications", response_model=list[NotificationOut])
def get_incident_notifications(incident_id: str, db: Session = Depends(get_db)):
    return incident_service.list_notifications(db, incident_id)


@router.post("/notifications/{notification_id}/read", response_model=NotificationOut)
def mark_notification_read(notification_id: str, db: Session = Depends(get_db)):
    ntf = incident_service.mark_notification_read(db, notification_id)
    if not ntf:
        raise HTTPException(status_code=404, detail="Notification not found.")
    return ntf

