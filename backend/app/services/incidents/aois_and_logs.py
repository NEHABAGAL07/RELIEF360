from datetime import datetime, timezone
from typing import List, Optional
from geoalchemy2.shape import from_shape
from shapely.geometry import shape
from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session

from app.models.geospatial import ProcessingJob, SatelliteScene
from app.models.incident import AppNotification, AreaOfInterest, AuditLog, DisasterIncident, new_id
from app.models.operations import FieldReport, OfficialAlert
from app.schemas.incident import (
    AoiCreate,
    AoiOut,
    AuditLogOut,
    NotificationOut,
    ProcessingJobOut,
    TimelineEventOut,
)
from app.services.geometry_utils import compute_geodesic_area_km2, geom_to_geojson, validate_polygon_geojson
from app.services.incidents.crud import record_audit_impl


def create_aoi(db: Session, incident_id: str, payload: AoiCreate, actor_role: str = "operator") -> Optional[AoiOut]:
    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        return None
    shp = validate_polygon_geojson(payload.geometry)
    wkb = from_shape(shp, srid=4326)
    aoi = AreaOfInterest(
        id=new_id("aoi"),
        incident_id=incident_id,
        name=payload.name,
        geom=wkb,
        source_data="operator_drawn",
        is_demo=inc.is_demo,
    )
    db.add(aoi)
    record_audit_impl(
        db,
        action="aoi_created",
        entity_type="AreaOfInterest",
        entity_id=aoi.id,
        incident_id=incident_id,
        actor_role=actor_role,
        details={"name": aoi.name},
    )
    db.commit()
    db.refresh(aoi)
    return AoiOut(
        id=aoi.id,
        incident_id=aoi.incident_id,
        name=aoi.name,
        geometry=geom_to_geojson(aoi.geom) or payload.geometry,
        area_km2=compute_geodesic_area_km2(shp),
        source_data=aoi.source_data,
        is_demo=aoi.is_demo,
        created_at=aoi.created_at,
    )


def list_aois(db: Session, incident_id: str) -> List[AoiOut]:
    rows = db.execute(
        select(AreaOfInterest).where(AreaOfInterest.incident_id == incident_id)
    ).scalars().all()
    out: List[AoiOut] = []
    for r in rows:
        gj = geom_to_geojson(r.geom) or {}
        area = compute_geodesic_area_km2(shape(gj)) if gj else 0.0
        out.append(
            AoiOut(
                id=r.id,
                incident_id=r.incident_id,
                name=r.name,
                geometry=gj,
                area_km2=area,
                source_data=r.source_data,
                is_demo=r.is_demo,
                created_at=r.created_at,
            )
        )
    return out


def get_incident_timeline(db: Session, incident_id: str) -> Optional[List[TimelineEventOut]]:
    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        return None
    events: List[TimelineEventOut] = []

    scenes = db.execute(
        select(SatelliteScene).where(SatelliteScene.incident_id == incident_id)
    ).scalars().all()
    for s in scenes:
        if s.acquisition_time:
            events.append(
                TimelineEventOut(
                    id=s.id,
                    kind="scene",
                    title=f"{s.sensor} ({s.role.replace('_', ' ')})",
                    subtitle=s.scene_id,
                    timestamp=s.acquisition_time,
                    status="available",
                    is_demo=s.is_demo,
                )
            )

    jobs = db.execute(
        select(ProcessingJob).where(ProcessingJob.incident_id == incident_id)
    ).scalars().all()
    for j in jobs:
        events.append(
            TimelineEventOut(
                id=j.id,
                kind="job",
                title=f"Analysis Job: {j.job_type}",
                subtitle=j.stage,
                timestamp=j.completed_at or j.started_at or j.created_at,
                status=j.status,
                is_demo=j.is_demo,
            )
        )

    reports = db.execute(
        select(FieldReport).where(FieldReport.incident_id == incident_id)
    ).scalars().all()
    for fr in reports:
        events.append(
            TimelineEventOut(
                id=fr.id,
                kind="field_report",
                title=f"Field Report: {fr.report_type.replace('_', ' ')}",
                subtitle=fr.summary,
                timestamp=fr.created_at,
                status=fr.verification_status,
                is_demo=fr.is_demo,
            )
        )

    alerts = db.execute(
        select(OfficialAlert).where(OfficialAlert.incident_id == incident_id)
    ).scalars().all()
    for a in alerts:
        events.append(
            TimelineEventOut(
                id=a.id,
                kind="alert",
                title=a.headline,
                subtitle=a.issuer,
                timestamp=a.issued_at or a.retrieved_at,
                status=a.verification_status,
                is_demo=False,
            )
        )

    audits = db.execute(
        select(AuditLog)
        .where(AuditLog.incident_id == incident_id)
        .order_by(desc(AuditLog.created_at))
        .limit(15)
    ).scalars().all()
    for au in audits:
        events.append(
            TimelineEventOut(
                id=au.id,
                kind="audit",
                title=au.action.replace("_", " "),
                subtitle=f"{au.entity_type} · {au.actor_role}",
                timestamp=au.created_at,
                status="logged",
                is_demo=inc.is_demo,
            )
        )

    events.sort(key=lambda e: e.timestamp, reverse=True)
    return events


def list_notifications(db: Session, incident_id: Optional[str] = None) -> List[NotificationOut]:
    stmt = select(AppNotification).order_by(desc(AppNotification.created_at)).limit(30)
    if incident_id:
        stmt = stmt.where(or_(AppNotification.incident_id == incident_id, AppNotification.incident_id.is_(None)))
    rows = db.execute(stmt).scalars().all()
    return [NotificationOut.model_validate(r) for r in rows]


def mark_notification_read(db: Session, notification_id: str) -> Optional[NotificationOut]:
    obj = db.get(AppNotification, notification_id)
    if not obj:
        return None
    obj.is_read = True
    obj.read_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(obj)
    return NotificationOut.model_validate(obj)


def list_processing_jobs(db: Session, incident_id: str, limit: int = 50) -> List[ProcessingJobOut]:
    rows = db.execute(
        select(ProcessingJob)
        .where(ProcessingJob.incident_id == incident_id)
        .order_by(desc(ProcessingJob.created_at))
        .limit(limit)
    ).scalars().all()
    return [ProcessingJobOut.model_validate(r) for r in rows]


def list_audit_logs(db: Session, incident_id: str, limit: int = 100) -> List[AuditLogOut]:
    rows = db.execute(
        select(AuditLog)
        .where(AuditLog.incident_id == incident_id)
        .order_by(desc(AuditLog.created_at))
        .limit(limit)
    ).scalars().all()
    return [AuditLogOut.model_validate(r) for r in rows]
