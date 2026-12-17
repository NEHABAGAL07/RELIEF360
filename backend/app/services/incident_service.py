from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from geoalchemy2.functions import ST_Intersects, ST_MakeEnvelope
from geoalchemy2.shape import from_shape
from shapely.geometry import MultiPolygon, Point, Polygon, shape
from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.orm import Session, joinedload, load_only

from app.models.geospatial import (
    FloodPolygon,
    FloodResult,
    InfrastructureAsset,
    PopulationExposure,
    ProcessingJob,
    RoadSegment,
    SatelliteScene,
    Settlement,
    VulnerabilityAssessment,
)
from app.models.incident import AppNotification, AreaOfInterest, AuditLog, DisasterIncident, IncidentSource, new_id
from app.models.operations import (
    ConnectivityResult,
    FieldReport,
    OfficialAlert,
    RescueMission,
    RescueRoute,
    RescueTeam,
    SituationReport,
)
from app.schemas.incident import (
    AoiCreate,
    AoiOut,
    AuditLogOut,
    DataAvailabilityOut,
    FeatureDetailOut,
    GeoJSONFeatureCollection,
    IncidentCreate,
    IncidentListResponse,
    IncidentOut,
    IncidentSourceOut,
    IncidentSummaryStats,
    IncidentUpdate,
    NotificationOut,
    ProcessingJobOut,
    TimelineEventOut,
)
from app.services.geometry_utils import (
    compute_geodesic_area_km2,
    geom_to_bbox,
    geom_to_centroid_lonlat,
    geom_to_geojson,
    geojson_to_wkb,
    parse_bbox_param,
    simplify_geom_geojson,
    validate_polygon_geojson,
)
from app.services.realtime_service import ws_hub


def record_audit(
    db: Session,
    action: str,
    entity_type: str,
    entity_id: Optional[str] = None,
    incident_id: Optional[str] = None,
    actor_role: str = "operator",
    details: Optional[dict] = None,
) -> AuditLog:
    entry = AuditLog(
        id=new_id("aud"),
        incident_id=incident_id,
        actor_role=actor_role,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        details=details or {},
    )
    db.add(entry)
    return entry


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


def create_incident(db: Session, payload: IncidentCreate, actor_role: str = "operator") -> IncidentOut:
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

    record_audit(
        db,
        action="incident_created",
        entity_type="DisasterIncident",
        entity_id=inc.id,
        incident_id=inc.id,
        actor_role=actor_role,
        details={"name": inc.name, "mode": inc.mode, "is_demo": is_demo},
    )
    db.commit()
    db.refresh(inc)
    out = serialize_incident(inc)
    ws_hub.emit_sync(
        "incident_created",
        {"id": inc.id, "name": inc.name, "hazard_type": inc.hazard_type, "severity": inc.severity},
        incident_id=inc.id,
    )
    return out


def update_incident(
    db: Session,
    incident_id: str,
    payload: IncidentUpdate,
    actor_role: str = "operator",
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

    record_audit(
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


def delete_incident(
    db: Session,
    incident_id: str,
    actor_role: str = "operator",
) -> bool:
    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        return False
    name = inc.name
    db.delete(inc)
    record_audit(
        db,
        action="incident_deleted",
        entity_type="DisasterIncident",
        entity_id=incident_id,
        incident_id=None,
        actor_role=actor_role,
        details={"deleted_incident_id": incident_id, "name": name},
    )
    db.commit()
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
    stmt = select(DisasterIncident).options(joinedload(DisasterIncident.sources))
    if not include_demo:
        stmt = stmt.where(DisasterIncident.is_demo.is_(False))

    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                DisasterIncident.name.ilike(like),
                DisasterIncident.description.ilike(like),
                DisasterIncident.state.ilike(like),
                DisasterIncident.district.ilike(like),
            )
        )
    if hazard:
        stmt = stmt.where(DisasterIncident.hazard_type == hazard)
    if mode:
        stmt = stmt.where(DisasterIncident.mode == mode)
    if status:
        stmt = stmt.where(DisasterIncident.status == status)
    if state:
        stmt = stmt.where(DisasterIncident.state.ilike(f"%{state.strip()}%"))
    if district:
        stmt = stmt.where(DisasterIncident.district.ilike(f"%{district.strip()}%"))
    if severity:
        stmt = stmt.where(DisasterIncident.severity == severity)
    if start_date:
        stmt = stmt.where(DisasterIncident.start_date >= start_date)
    if end_date:
        stmt = stmt.where(DisasterIncident.start_date <= end_date)
    if bbox:
        minx, miny, maxx, maxy = parse_bbox_param(bbox)
        env = ST_MakeEnvelope(minx, miny, maxx, maxy, 4326)
        stmt = stmt.where(
            or_(
                ST_Intersects(DisasterIncident.centroid_geom, env),
                ST_Intersects(DisasterIncident.affected_area_geom, env),
            )
        )

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = db.execute(count_stmt).scalar() or 0

    order_map = {
        "updated_desc": desc(DisasterIncident.updated_at),
        "start_desc": desc(DisasterIncident.start_date),
        "start_asc": asc(DisasterIncident.start_date),
        "name_asc": asc(DisasterIncident.name),
    }
    stmt = stmt.order_by(order_map.get(sort, desc(DisasterIncident.updated_at)))
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)

    rows = db.execute(stmt).unique().scalars().all()
    return IncidentListResponse(
        items=[serialize_incident(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


def get_incident(db: Session, incident_id: str) -> Optional[IncidentOut]:
    stmt = (
        select(DisasterIncident)
        .options(joinedload(DisasterIncident.sources))
        .where(DisasterIncident.id == incident_id)
    )
    inc = db.execute(stmt).unique().scalar_one_or_none()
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


def get_incident_summary_stats(db: Session, incident_id: str) -> Optional[IncidentSummaryStats]:
    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        return None

    flood_res = db.execute(
        select(FloodResult)
        .where(FloodResult.incident_id == incident_id)
        .order_by(desc(FloodResult.processing_timestamp))
    ).scalars().first()

    # Load only lightweight status columns (skipping heavy PostGIS geometries and JSON attributes)
    assets = db.execute(
        select(InfrastructureAsset)
        .options(
            load_only(
                InfrastructureAsset.id,
                InfrastructureAsset.asset_type,
                InfrastructureAsset.exposure_status,
                InfrastructureAsset.operational_status,
            )
        )
        .where(InfrastructureAsset.incident_id == incident_id)
    ).scalars().all()
    roads = db.execute(
        select(RoadSegment)
        .options(
            load_only(
                RoadSegment.id,
                RoadSegment.flood_exposed,
                RoadSegment.operational_status,
            )
        )
        .where(RoadSegment.incident_id == incident_id)
    ).scalars().all()
    settlements = db.execute(
        select(Settlement)
        .options(load_only(Settlement.id, Settlement.isolation_status))
        .where(Settlement.incident_id == incident_id)
    ).scalars().all()
    pop_res = db.execute(
        select(PopulationExposure)
        .where(PopulationExposure.incident_id == incident_id)
        .order_by(desc(PopulationExposure.processing_timestamp))
    ).scalars().first()
    missions_count = db.execute(
        select(func.count()).where(
            RescueMission.incident_id == incident_id,
            RescueMission.status.in_(["planned", "dispatched", "active", "rerouted"]),
        )
    ).scalar() or 0
    field_reports_count = db.execute(
        select(func.count()).where(FieldReport.incident_id == incident_id)
    ).scalar() or 0

    buildings = [a for a in assets if a.asset_type == "building"]
    hospitals = [a for a in assets if a.asset_type == "hospital"]
    shelters = [a for a in assets if a.asset_type == "shelter"]
    bridges = [a for a in assets if a.asset_type == "bridge"]

    has_flood = flood_res is not None and flood_res.status == "completed"
    buildings_exposed = (
        sum(1 for b in buildings if b.exposure_status == "potentially_exposed")
        if has_flood
        else None
    )
    roads_exposed = sum(1 for r in roads if r.flood_exposed) if has_flood else None
    roads_blocked = sum(1 for r in roads if r.operational_status in ("blocked", "destroyed"))
    bridges_blocked = sum(1 for b in bridges if b.operational_status in ("blocked", "destroyed"))

    has_isolation = any(s.isolation_status != "not_analyzed" for s in settlements)
    settlements_isolated = (
        sum(1 for s in settlements if s.isolation_status == "isolated")
        if has_isolation
        else None
    )

    return IncidentSummaryStats(
        incident_id=inc.id,
        is_demo=inc.is_demo,
        data_role=inc.data_role,
        analysis_status=flood_res.status if flood_res else inc.analysis_status,
        flood_area_km2=flood_res.total_area_km2 if flood_res else None,
        flood_status=flood_res.status if flood_res else "Not analyzed",
        buildings_total=len(buildings),
        buildings_exposed=buildings_exposed,
        roads_total=len(roads),
        roads_exposed=roads_exposed,
        roads_blocked=roads_blocked,
        bridges_total=len(bridges),
        bridges_blocked=bridges_blocked,
        settlements_total=len(settlements),
        settlements_isolated=settlements_isolated,
        hospitals_total=len(hospitals),
        shelters_total=len(shelters),
        population_exposed=pop_res.total_exposed if pop_res and pop_res.status == "completed" else None,
        population_status=pop_res.status if pop_res else "Unavailable",
        population_methodology=pop_res.methodology if pop_res else None,
        active_missions=missions_count,
        field_reports_count=field_reports_count,
        last_updated=inc.updated_at,
    )


def get_layer_geojson(
    db: Session,
    incident_id: str,
    layer_name: str,
    bbox: Optional[str] = None,
    limit: int = 2000,
    simplify: Optional[float] = None,
) -> Optional[GeoJSONFeatureCollection]:
    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        return None

    env = None
    if bbox:
        minx, miny, maxx, maxy = parse_bbox_param(bbox)
        env = ST_MakeEnvelope(minx, miny, maxx, maxy, 4326)

    features: List[Dict[str, Any]] = []
    source_attr = "RELIEF360"
    data_role = "demo" if inc.is_demo else "official_reported"
    status = "available"

    if layer_name in ("flood", "flood_severity"):
        stmt = select(FloodPolygon).where(
            FloodPolygon.incident_id == incident_id,
            FloodPolygon.data_role != "validation_reference",  # Structural guard
        )
        if env is not None:
            stmt = stmt.where(ST_Intersects(FloodPolygon.geom, env))
        rows = db.execute(stmt.limit(limit)).scalars().all()
        if not rows:
            status = "empty"
        source_attr = rows[0].source_data if rows else "No flood analysis completed"
        data_role = "demo" if inc.is_demo else "model_estimate"
        for r in rows:
            features.append({
                "type": "Feature",
                "id": r.id,
                "geometry": simplify_geom_geojson(r.geom, simplify),
                "properties": {
                    "id": r.id,
                    "feature_type": "flood_polygon",
                    "name": f"Flood Zone ({r.severity_class or 'unclassified'})",
                    "area_km2": r.area_km2,
                    "severity_class": r.severity_class,
                    "confidence": r.confidence,
                    "source_data": r.source_data,
                    "pipeline_version": r.pipeline_version,
                    "processing_timestamp": r.processing_timestamp.isoformat(),
                    "is_demo": r.is_demo,
                    "data_role": r.data_role,
                },
            })

    elif layer_name in ("buildings", "affected_buildings", "bridges", "hospitals", "shelters", "schools", "government", "critical_infra"):
        type_map = {
            "buildings": "building",
            "affected_buildings": "building",
            "bridges": "bridge",
            "hospitals": "hospital",
            "shelters": "shelter",
            "schools": "school",
            "government": "government",
            "critical_infra": "critical_infra",
        }
        stmt = select(InfrastructureAsset).where(
            InfrastructureAsset.incident_id == incident_id,
            InfrastructureAsset.asset_type == type_map[layer_name],
        )
        if layer_name == "affected_buildings":
            stmt = stmt.where(InfrastructureAsset.exposure_status == "potentially_exposed")
        if env is not None:
            stmt = stmt.where(ST_Intersects(InfrastructureAsset.geom, env))
        rows = db.execute(stmt.limit(limit)).scalars().all()
        if not rows:
            status = "empty"
        source_attr = rows[0].source_data if rows else "OpenStreetMap (ODbL)"
        for r in rows:
            features.append({
                "type": "Feature",
                "id": r.id,
                "geometry": geom_to_geojson(r.geom),
                "properties": {
                    "id": r.id,
                    "feature_type": r.asset_type,
                    "name": r.name,
                    "osm_id": r.osm_id,
                    "exposure_status": r.exposure_status,
                    "field_damage_status": r.field_damage_status,
                    "operational_status": r.operational_status,
                    "confidence": r.confidence,
                    "source_data": r.source_data,
                    "is_demo": r.is_demo,
                },
            })

    elif layer_name in ("roads", "blocked_roads"):
        stmt = select(RoadSegment).where(RoadSegment.incident_id == incident_id)
        if layer_name == "blocked_roads":
            stmt = stmt.where(RoadSegment.operational_status.in_(["blocked", "destroyed"]))
        if env is not None:
            stmt = stmt.where(ST_Intersects(RoadSegment.geom, env))
        rows = db.execute(stmt.limit(limit)).scalars().all()
        if not rows:
            status = "empty"
        source_attr = rows[0].source_data if rows else "OpenStreetMap (ODbL)"
        for r in rows:
            features.append({
                "type": "Feature",
                "id": r.id,
                "geometry": simplify_geom_geojson(r.geom, simplify),
                "properties": {
                    "id": r.id,
                    "feature_type": "road",
                    "name": r.name or "Unnamed Road",
                    "highway_type": r.highway_type,
                    "length_m": r.length_m,
                    "max_speed_kmh": r.max_speed_kmh,
                    "is_bridge": r.is_bridge,
                    "flood_exposed": r.flood_exposed,
                    "operational_status": r.operational_status,
                    "source_data": r.source_data,
                    "is_demo": r.is_demo,
                },
            })

    elif layer_name in ("settlements", "isolated_settlements"):
        stmt = select(Settlement).where(Settlement.incident_id == incident_id)
        if layer_name == "isolated_settlements":
            stmt = stmt.where(Settlement.isolation_status == "isolated")
        if env is not None:
            stmt = stmt.where(ST_Intersects(Settlement.geom, env))
        rows = db.execute(stmt).scalars().all()
        if not rows:
            status = "empty"
        source_attr = rows[0].source_data if rows else "OpenStreetMap (ODbL)"
        for r in rows:
            features.append({
                "type": "Feature",
                "id": r.id,
                "geometry": geom_to_geojson(r.geom),
                "properties": {
                    "id": r.id,
                    "feature_type": "settlement",
                    "name": r.name,
                    "settlement_type": r.settlement_type,
                    "exposure_status": r.exposure_status,
                    "isolation_status": r.isolation_status,
                    "population_estimate": r.population_estimate,
                    "priority_score": r.priority_score,
                    "source_data": r.source_data,
                    "is_demo": r.is_demo,
                },
            })

    elif layer_name == "rescue_teams":
        stmt = select(RescueTeam).where(RescueTeam.incident_id == incident_id)
        rows = db.execute(stmt).scalars().all()
        if not rows:
            status = "empty"
        for r in rows:
            if r.current_geom is None:
                continue
            features.append({
                "type": "Feature",
                "id": r.id,
                "geometry": geom_to_geojson(r.current_geom),
                "properties": {
                    "id": r.id,
                    "feature_type": "rescue_team",
                    "name": r.name,
                    "team_type": r.team_type,
                    "status": r.status,
                    "capacity": r.capacity,
                    "is_demo": r.is_demo,
                },
            })

    elif layer_name in ("rescue_routes", "alternate_routes"):
        kind = "alternate" if layer_name == "alternate_routes" else "primary"
        stmt = select(RescueRoute).where(
            RescueRoute.incident_id == incident_id,
            RescueRoute.route_kind == kind,
            RescueRoute.status == "feasible",
        )
        rows = db.execute(stmt).scalars().all()
        if not rows:
            status = "empty"
        for r in rows:
            if r.geom is None:
                continue
            features.append({
                "type": "Feature",
                "id": r.id,
                "geometry": geom_to_geojson(r.geom),
                "properties": {
                    "id": r.id,
                    "feature_type": "rescue_route",
                    "name": f"{r.origin_name} → {r.destination_name}",
                    "route_kind": r.route_kind,
                    "status": r.status,
                    "distance_km": r.distance_km,
                    "estimated_time_min": r.estimated_time_min,
                    "algorithm_version": r.algorithm_version,
                    "is_demo": r.is_demo,
                },
            })

    elif layer_name == "vulnerability":
        stmt = select(VulnerabilityAssessment).where(
            or_(
                VulnerabilityAssessment.incident_id == incident_id,
                VulnerabilityAssessment.incident_id.is_(None),
            )
        )
        if env is not None:
            stmt = stmt.where(ST_Intersects(VulnerabilityAssessment.geom, env))
        rows = db.execute(stmt).scalars().all()
        if not rows:
            status = "empty"
        source_attr = rows[0].source_data if rows else "Copernicus DEM"
        for r in rows:
            features.append({
                "type": "Feature",
                "id": r.id,
                "geometry": geom_to_geojson(r.geom),
                "properties": {
                    "id": r.id,
                    "feature_type": "vulnerability_zone",
                    "name": f"{r.region_name} ({r.susceptibility_level} susceptibility)",
                    "susceptibility_level": r.susceptibility_level,
                    "mean_elevation_m": r.mean_elevation_m,
                    "mean_slope_deg": r.mean_slope_deg,
                    "methodology": r.methodology,
                    "limitations": r.limitations,
                    "source_data": r.source_data,
                    "is_demo": r.is_demo,
                },
            })
    else:
        raise ValueError(f"Unsupported layer '{layer_name}'.")

    return GeoJSONFeatureCollection(
        layer=layer_name,
        incident_id=incident_id,
        is_demo=inc.is_demo,
        data_role=data_role,
        status=status,
        source_attribution=source_attr,
        features=features,
    )


def get_feature_detail(
    db: Session,
    incident_id: str,
    feature_type: str,
    feature_id: str,
) -> Optional[FeatureDetailOut]:
    if feature_type in ("building", "hospital", "shelter", "bridge", "school", "government", "critical_infra", "infrastructure"):
        obj = db.get(InfrastructureAsset, feature_id)
        if not obj or obj.incident_id != incident_id:
            return None
        return FeatureDetailOut(
            id=obj.id,
            feature_type=obj.asset_type,
            incident_id=obj.incident_id,
            name=obj.name,
            properties={
                "osm_id": obj.osm_id,
                "exposure_status": obj.exposure_status,
                "field_damage_status": obj.field_damage_status,
                "operational_status": obj.operational_status,
                **(obj.attributes or {}),
            },
            geometry=geom_to_geojson(obj.geom),
            source_data=obj.source_data,
            data_role="demo" if obj.is_demo else "official_reported",
            is_demo=obj.is_demo,
            confidence=obj.confidence,
            timestamp=obj.created_at,
            limitations="Satellite exposure does not confirm structural damage; requires field inspection.",
        )

    if feature_type == "settlement":
        obj = db.get(Settlement, feature_id)
        if not obj or obj.incident_id != incident_id:
            return None
        return FeatureDetailOut(
            id=obj.id,
            feature_type="settlement",
            incident_id=obj.incident_id,
            name=obj.name,
            properties={
                "settlement_type": obj.settlement_type,
                "exposure_status": obj.exposure_status,
                "isolation_status": obj.isolation_status,
                "population_estimate": obj.population_estimate if obj.population_estimate is not None else "Unavailable",
                "population_methodology": obj.population_methodology or "No permitted population dataset attached",
                "priority_score": obj.priority_score,
            },
            geometry=geom_to_geojson(obj.geom),
            source_data=obj.source_data,
            data_role="demo" if obj.is_demo else "model_estimate",
            is_demo=obj.is_demo,
        )

    if feature_type == "road":
        obj = db.get(RoadSegment, feature_id)
        if not obj or obj.incident_id != incident_id:
            return None
        return FeatureDetailOut(
            id=obj.id,
            feature_type="road",
            incident_id=obj.incident_id,
            name=obj.name or "Unnamed Road Segment",
            properties={
                "osm_id": obj.osm_id,
                "highway_type": obj.highway_type,
                "length_m": obj.length_m,
                "max_speed_kmh": obj.max_speed_kmh,
                "is_bridge": obj.is_bridge,
                "flood_exposed": obj.flood_exposed,
                "operational_status": obj.operational_status,
            },
            geometry=geom_to_geojson(obj.geom),
            source_data=obj.source_data,
            data_role="demo" if obj.is_demo else "official_reported",
            is_demo=obj.is_demo,
        )

    if feature_type == "flood_polygon":
        obj = db.get(FloodPolygon, feature_id)
        if not obj or obj.incident_id != incident_id or obj.data_role == "validation_reference":
            return None
        return FeatureDetailOut(
            id=obj.id,
            feature_type="flood_polygon",
            incident_id=obj.incident_id,
            name=f"Flood Extent Polygon ({obj.severity_class or 'mapped'})",
            properties={
                "area_km2": obj.area_km2,
                "severity_class": obj.severity_class,
                "pipeline_version": obj.pipeline_version,
            },
            geometry=geom_to_geojson(obj.geom),
            source_data=obj.source_data,
            data_role=obj.data_role,
            is_demo=obj.is_demo,
            confidence=obj.confidence,
            timestamp=obj.processing_timestamp,
        )

    if feature_type == "rescue_team":
        obj = db.get(RescueTeam, feature_id)
        if not obj or obj.incident_id != incident_id:
            return None
        return FeatureDetailOut(
            id=obj.id,
            feature_type="rescue_team",
            incident_id=obj.incident_id,
            name=obj.name,
            properties={
                "team_type": obj.team_type,
                "status": obj.status,
                "capacity": obj.capacity,
            },
            geometry=geom_to_geojson(obj.current_geom),
            source_data="RELIEF360 Operations",
            data_role="demo" if obj.is_demo else "field_confirmed",
            is_demo=obj.is_demo,
            timestamp=obj.updated_at,
        )

    if feature_type == "rescue_route":
        obj = db.get(RescueRoute, feature_id)
        if not obj or obj.incident_id != incident_id:
            return None
        return FeatureDetailOut(
            id=obj.id,
            feature_type="rescue_route",
            incident_id=obj.incident_id,
            name=f"{obj.origin_name} → {obj.destination_name}",
            properties={
                "route_kind": obj.route_kind,
                "status": obj.status,
                "distance_km": obj.distance_km,
                "estimated_time_min": obj.estimated_time_min,
                "assumptions": obj.assumptions,
                "algorithm_version": obj.algorithm_version,
                "graph_version": obj.graph_version,
            },
            geometry=geom_to_geojson(obj.geom),
            source_data="RELIEF360 Routing Engine",
            data_role="demo" if obj.is_demo else "model_estimate",
            is_demo=obj.is_demo,
            timestamp=obj.created_at,
        )

    return None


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
    record_audit(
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

