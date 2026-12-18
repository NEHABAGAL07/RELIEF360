from datetime import datetime, timezone
from typing import Callable, Optional
from geoalchemy2.shape import from_shape
from shapely.geometry import Point
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models.geospatial import (
    FloodResult,
    InfrastructureAsset,
    PopulationExposure,
    RoadSegment,
    SatelliteScene,
)
from app.models.incident import AppNotification, AuditLog, DisasterIncident, IncidentSource, new_id
from app.models.operations import ConnectivityResult, SituationReport
from app.repositories import IncidentRepository
from app.schemas.incident import (
    DataAvailabilityOut,
    IncidentCreate,
    IncidentListResponse,
    IncidentOut,
    IncidentSourceOut,
    IncidentUpdate,
)
from app.services.geometry_utils import (
    geom_to_bbox,
    geom_to_centroid_lonlat,
    parse_bbox_param,
    validate_polygon_geojson,
)
from app.services.realtime_service import ws_hub


def record_audit_impl(
    db: Session,
    action: str,
    entity_type: str,
    entity_id: Optional[str] = None,
    incident_id: Optional[str] = None,
    actor_role: str = "operator",
    details: Optional[dict] = None,
    user_id: Optional[str] = None,
) -> AuditLog:
    return IncidentRepository(db).record_audit(
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        incident_id=incident_id,
        actor_role=actor_role,
        user_id=user_id,
        details=details,
    )


def serialize_incident(inc: DisasterIncident) -> IncidentOut:
    return IncidentOut(
        id=inc.id,
        name=inc.name,
        hazard_type=inc.hazard_type,
        mode=inc.mode,
        status=inc.status,
        start_date=inc.start_date,
        end_date=inc.end_date,
        date_precision=inc.date_precision,
        date_notes=inc.date_notes,
        country=inc.country,
        state=inc.state,
        district=inc.district,
        place_names=inc.place_names,
        centroid=geom_to_centroid_lonlat(inc.centroid_geom),
        bbox=geom_to_bbox(inc.affected_area_geom),
        description=inc.description,
        severity=inc.severity,
        severity_evidence=inc.severity_evidence,
        is_demo=inc.is_demo,
        data_role=inc.data_role,
        analysis_status=inc.analysis_status,
        data_availability=inc.data_availability,
        confidence=inc.confidence,
        limitations=inc.limitations,
        provenance=inc.provenance,
        version=inc.version,
        created_at=inc.created_at,
        updated_at=inc.updated_at,
        sources=[IncidentSourceOut.model_validate(s) for s in (inc.sources or [])],
    )


def create_incident_impl(
    db: Session,
    payload: IncidentCreate,
    actor_role: str = "operator",
    invalidate_cache_fn: Optional[Callable[[], None]] = None,
) -> IncidentOut:
    centroid_wkb = None
    if payload.lon is not None and payload.lat is not None:
        centroid_wkb = from_shape(Point(payload.lon, payload.lat), srid=4326)

    affected_wkb = None
    if payload.affected_area_geojson:
        shp = validate_polygon_geojson(payload.affected_area_geojson)
        affected_wkb = from_shape(shp, srid=4326)
        if centroid_wkb is None:
            centroid_wkb = from_shape(shp.centroid, srid=4326)

    is_demo = payload.is_demo or payload.mode == "demo"
    data_role = "demo" if is_demo else "official_reported"

    inc = DisasterIncident(
        id=new_id("inc"),
        name=payload.name,
        hazard_type=payload.hazard_type,
        mode="demo" if is_demo else payload.mode,
        status=payload.status,
        start_date=payload.start_date,
        end_date=payload.end_date,
        date_precision=payload.date_precision,
        date_notes=payload.date_notes,
        country=payload.country,
        state=payload.state,
        district=payload.district,
        place_names=payload.place_names or [],
        centroid_geom=centroid_wkb,
        affected_area_geom=affected_wkb,
        description=payload.description,
        severity=payload.severity,
        severity_evidence=payload.severity_evidence,
        is_demo=is_demo,
        data_role=data_role,
        analysis_status="not_started",
        data_availability={
            "incident_record": "available",
            "imagery": "not_checked",
            "analysis": "not_started",
            "infrastructure": "not_loaded",
            "population": "unavailable",
        },
        provenance={
            "created_by_role": actor_role,
            "is_demo": is_demo,
        },
    )
    db.add(inc)
    db.flush()

    if payload.source_organization:
        src = IncidentSource(
            id=new_id("src"),
            incident_id=inc.id,
            source_organization=payload.source_organization,
            external_ref=payload.source_url or inc.id,
            source_url=payload.source_url,
            official_verification_status="demo" if is_demo else payload.official_verification_status,
            summary="Primary record source",
        )
        db.add(src)

    record_audit_impl(
        db,
        action="incident_created",
        entity_type="DisasterIncident",
        entity_id=inc.id,
        incident_id=inc.id,
        actor_role=actor_role,
        details={"name": inc.name, "mode": inc.mode, "is_demo": is_demo},
    )
    db.commit()
    if invalidate_cache_fn:
        invalidate_cache_fn()
    db.refresh(inc)
    out = serialize_incident(inc)
    ws_hub.emit_sync(
        "incident_created",
        {"id": inc.id, "name": inc.name, "hazard_type": inc.hazard_type, "severity": inc.severity},
        incident_id=inc.id,
    )
    return out


def update_incident_impl(
    db: Session,
    incident_id: str,
    payload: IncidentUpdate,
    actor_role: str = "operator",
    invalidate_cache_fn: Optional[Callable[[], None]] = None,
) -> Optional[IncidentOut]:
    stmt = (
        select(DisasterIncident)
        .options(joinedload(DisasterIncident.sources))
        .where(DisasterIncident.id == incident_id)
    )
    inc = db.execute(stmt).unique().scalar_one_or_none()
    if not inc:
        return None

    old_severity = inc.severity
    old_status = inc.status
    updates = payload.model_dump(exclude_unset=True)

    lat = updates.pop("lat", None)
    lon = updates.pop("lon", None)
    affected_gj = updates.pop("affected_area_geojson", None)

    if affected_gj is not None:
        shp = validate_polygon_geojson(affected_gj)
        inc.affected_area_geom = from_shape(shp, srid=4326)
        if lat is None and lon is None:
            inc.centroid_geom = from_shape(shp.centroid, srid=4326)

    if lat is not None and lon is not None:
        inc.centroid_geom = from_shape(Point(lon, lat), srid=4326)

    for key, val in updates.items():
        setattr(inc, key, val)

    inc.version = (inc.version or 1) + 1
    inc.updated_at = datetime.now(timezone.utc)

    record_audit_impl(
        db,
        action="incident_updated",
        entity_type="DisasterIncident",
        entity_id=inc.id,
        incident_id=inc.id,
        actor_role=actor_role,
        details={
            "fields": list(updates.keys()),
            "old_severity": old_severity,
            "new_severity": inc.severity,
            "old_status": old_status,
            "new_status": inc.status,
            "version": inc.version,
        },
    )

    severity_changed = payload.severity is not None and payload.severity != old_severity
    if severity_changed:
        db.add(
            AppNotification(
                id=new_id("ntf"),
                incident_id=inc.id,
                target_role="operator",
                severity="critical" if str(inc.severity).lower() in ("critical", "high") else "warning",
                title=f"Incident Severity Updated: {inc.severity}",
                message=f"{inc.name} severity changed from '{old_severity or 'unset'}' to '{inc.severity}'.",
                metadata_json={"old_severity": old_severity, "new_severity": inc.severity},
            )
        )

    db.commit()
    if invalidate_cache_fn:
        invalidate_cache_fn()
    db.refresh(inc)
    out = serialize_incident(inc)
    ws_hub.emit_sync(
        "incident_severity_changed" if severity_changed else "incident_updated",
        {
            "id": inc.id,
            "name": inc.name,
            "status": inc.status,
            "severity": inc.severity,
            "version": inc.version,
        },
        incident_id=inc.id,
    )
    return out


def delete_incident_impl(
    db: Session,
    incident_id: str,
    actor_role: str = "operator",
    invalidate_cache_fn: Optional[Callable[[], None]] = None,
) -> bool:
    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        return False
    name = inc.name
    db.delete(inc)
    record_audit_impl(
        db,
        action="incident_deleted",
        entity_type="DisasterIncident",
        entity_id=incident_id,
        incident_id=None,
        actor_role=actor_role,
        details={"deleted_incident_id": incident_id, "name": name},
    )
    db.commit()
    if invalidate_cache_fn:
        invalidate_cache_fn()
    ws_hub.emit_sync("incident_deleted", {"id": incident_id, "name": name})
    return True


def list_incidents(
    db: Session,
    q: Optional[str] = None,
    hazard: Optional[str] = None,
    mode: Optional[str] = None,
    status: Optional[str] = None,
    state: Optional[str] = None,
    district: Optional[str] = None,
    severity: Optional[str] = None,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    bbox: Optional[str] = None,
    include_demo: bool = True,
    sort: str = "updated_desc",
    page: int = 1,
    page_size: int = 20,
) -> IncidentListResponse:
    bbox_bounds = parse_bbox_param(bbox) if bbox else None
    rows, total = IncidentRepository(db).list_filtered(
        q=q,
        hazard=hazard,
        mode=mode,
        status=status,
        state=state,
        district=district,
        severity=severity,
        start_date=start_date,
        end_date=end_date,
        bbox_bounds=bbox_bounds,
        include_demo=include_demo,
        sort=sort,
        page=page,
        page_size=page_size,
    )
    return IncidentListResponse(
        items=[serialize_incident(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


def get_incident(db: Session, incident_id: str) -> Optional[IncidentOut]:
    inc = IncidentRepository(db).get_with_sources(incident_id)
    if not inc:
        return None
    return serialize_incident(inc)


def get_data_availability(db: Session, incident_id: str) -> Optional[DataAvailabilityOut]:
    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        return None

    scenes_count = db.execute(
        select(func.count()).where(SatelliteScene.incident_id == incident_id)
    ).scalar() or 0
    flood_res = db.execute(
        select(FloodResult).where(FloodResult.incident_id == incident_id)
    ).scalars().first()
    infra_count = db.execute(
        select(func.count()).where(InfrastructureAsset.incident_id == incident_id)
    ).scalar() or 0
    road_count = db.execute(
        select(func.count()).where(RoadSegment.incident_id == incident_id)
    ).scalar() or 0
    pop_res = db.execute(
        select(PopulationExposure).where(PopulationExposure.incident_id == incident_id)
    ).scalars().first()
    conn_res = db.execute(
        select(ConnectivityResult).where(ConnectivityResult.incident_id == incident_id)
    ).scalars().first()
    rpt_count = db.execute(
        select(func.count()).where(SituationReport.incident_id == incident_id)
    ).scalar() or 0

    notes = []
    if inc.is_demo:
        notes.append("DEMO INCIDENT: All layers and estimates are synthetic/demo data for verification only.")
    if not pop_res or pop_res.status == "unavailable":
        notes.append("Population exposure requires a permitted gridded dataset (WorldPop/GPW); currently unavailable.")

    return DataAvailabilityOut(
        incident_id=inc.id,
        is_demo=inc.is_demo,
        incident_record="available",
        imagery_status="available" if scenes_count > 0 else "unavailable",
        analysis_status=flood_res.status if flood_res else inc.analysis_status,
        infrastructure_status="available" if (infra_count > 0 or road_count > 0) else "unavailable",
        population_status=pop_res.status if pop_res else "unavailable",
        connectivity_status="available" if conn_res else "not_started",
        report_status="available" if rpt_count > 0 else "not_generated",
        notes=notes,
    )
