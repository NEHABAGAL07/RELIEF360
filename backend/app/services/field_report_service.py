from typing import Any, Dict, List, Optional
from geoalchemy2.shape import from_shape
from shapely.geometry import Point
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.geospatial import InfrastructureAsset, RoadSegment, Settlement
from app.models.incident import AppNotification, DisasterIncident, new_id
from app.models.operations import FieldReport, RescueMission
from app.repositories import GeospatialRepository, OperationsRepository, transactional
from app.services.cache_service import invalidate_dashboard_cache
from app.services.connectivity_service import recompute_connectivity
from app.services.geometry_utils import geom_to_centroid_lonlat
from app.services.incident_service import record_audit
from app.services.realtime_service import ws_hub
from app.services.route_service import compute_and_save_route


def list_field_reports(db: Session, incident_id: str) -> List[Dict[str, Any]]:
    rows = OperationsRepository(db).list_field_reports(incident_id)
    return [
        {
            "id": r.id,
            "team_id": r.team_id,
            "reporter_name": r.reporter_name,
            "report_type": r.report_type,
            "target_feature_type": r.target_feature_type,
            "target_feature_id": r.target_feature_id,
            "operational_status": r.operational_status,
            "coordinates": geom_to_centroid_lonlat(r.geom),
            "summary": r.summary,
            "attachments": r.attachments or [],
            "verification_status": r.verification_status,
            "data_role": r.data_role,
            "is_demo": r.is_demo,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


def submit_field_report_and_reroute(
    db: Session,
    incident_id: str,
    reporter_name: str,
    report_type: str,
    summary: str,
    target_feature_type: Optional[str] = None,
    target_feature_id: Optional[str] = None,
    operational_status: Optional[str] = None,
    team_id: Optional[str] = None,
    lat: Optional[float] = None,
    lon: Optional[float] = None,
    attachments: Optional[List[Dict[str, Any]]] = None,
    actor_role: str = "field_team",
) -> Dict[str, Any]:
    """
    Implements the 7-step field-report-triggered dynamic rerouting workflow
    inside a single atomic transaction (no premature mid-workflow commits).
    """
    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        raise ValueError("Incident not found.")

    geo_repo = GeospatialRepository(db)
    geom = from_shape(Point(lon, lat), srid=4326) if (lat is not None and lon is not None) else None

    with transactional(db):
        fr = FieldReport(
            id=new_id("frp"),
            incident_id=incident_id,
            team_id=team_id,
            reporter_name=reporter_name,
            report_type=report_type,
            target_feature_type=target_feature_type,
            target_feature_id=target_feature_id,
            operational_status=operational_status,
            geom=geom,
            summary=summary,
            attachments=attachments,
            verification_status="field_confirmed",
            data_role="demo" if inc.is_demo else "field_confirmed",
            is_demo=inc.is_demo,
        )
        db.add(fr)
        db.flush()

        updated_features: List[str] = []
        if target_feature_id and operational_status:
            if target_feature_type == "road":
                rd = db.get(RoadSegment, target_feature_id)
                if rd and rd.incident_id == incident_id:
                    rd.operational_status = operational_status
                    updated_features.append(rd.id)
            elif target_feature_type in ("bridge", "building", "hospital", "shelter"):
                asset = db.get(InfrastructureAsset, target_feature_id)
                if asset and asset.incident_id == incident_id:
                    asset.operational_status = operational_status
                    if operational_status in ("blocked", "destroyed"):
                        asset.field_damage_status = "destroyed" if operational_status == "destroyed" else "damaged"
                    elif operational_status == "open":
                        asset.field_damage_status = "intact"
                    updated_features.append(asset.id)
                    # Use PostGIS ST_DWithin bridge lookup instead of degree-space loop
                    if asset.asset_type == "bridge":
                        for br in geo_repo.find_bridge_roads_near_asset(incident_id, asset):
                            br.operational_status = operational_status
                            updated_features.append(br.id)

        db.flush()

        # Step 2-3: Recompute connectivity without premature commit
        conn = recompute_connectivity(db, incident_id, actor_role=actor_role, auto_commit=False)

        # Step 4-6: Preload incident roads once and recalculate affected missions atomically
        missions = db.execute(
            select(RescueMission).where(RescueMission.incident_id == incident_id)
        ).scalars().all()
        settlements = db.execute(
            select(Settlement).where(Settlement.incident_id == incident_id)
        ).scalars().all()
        roads = db.execute(
            select(RoadSegment).where(RoadSegment.incident_id == incident_id)
        ).scalars().all()
        stl_by_id = {s.id: s for s in settlements}
        hub_stl = next((s for s in settlements if s.isolation_status == "connected"), settlements[0] if settlements else None)

        affected_missions = []
        for msn in missions:
            if not msn.target_settlement_id or msn.target_settlement_id not in stl_by_id:
                continue
            target_stl = stl_by_id[msn.target_settlement_id]
            if target_stl.isolation_status == "isolated":
                msn.route_status = "no_route_available"
                affected_missions.append({"mission_id": msn.id, "route_status": "no_route_available"})
            elif hub_stl and hub_stl.id != target_stl.id:
                routes = compute_and_save_route(
                    db,
                    incident_id,
                    hub_stl.id,
                    target_stl.id,
                    mission_id=msn.id,
                    actor_role=actor_role,
                    auto_commit=False,
                    roads=roads,
                )
                p_status = routes["primary"]["status"]
                msn.route_status = "rerouted" if p_status == "feasible" else "no_route_available"
                affected_missions.append({"mission_id": msn.id, "route_status": msn.route_status})

        # Step 7: Notify operator & field team + record audit inside same transaction
        isolated_count = conn.isolated_settlements if conn else 0
        ntf = AppNotification(
            id=new_id("ntf"),
            incident_id=incident_id,
            target_role="operator",
            severity="critical" if isolated_count > 0 else "warning",
            title=f"Field Update: {report_type.replace('_', ' ').title()}",
            message=f"{reporter_name}: {summary} | Isolated settlements: {isolated_count}. Affected missions recalculated: {len(affected_missions)}.",
            metadata_json={"field_report_id": fr.id, "affected_missions": affected_missions},
        )
        db.add(ntf)

        record_audit(
            db,
            action="field_report_submitted_and_rerouted",
            entity_type="FieldReport",
            entity_id=fr.id,
            incident_id=incident_id,
            actor_role=actor_role,
            details={
                "report_type": report_type,
                "updated_features": updated_features,
                "isolated_settlements": isolated_count,
                "affected_missions": affected_missions,
            },
        )

    invalidate_dashboard_cache()
    ws_hub.emit_sync(
        "field_report_created",
        {
            "field_report_id": fr.id,
            "report_type": report_type,
            "reporter_name": reporter_name,
            "isolated_settlements": isolated_count,
            "affected_missions": affected_missions,
        },
        incident_id=incident_id,
    )

    return {
        "field_report_id": fr.id,
        "updated_features": updated_features,
        "connectivity": {
            "total_settlements": conn.total_settlements if conn else 0,
            "isolated_settlements": isolated_count,
            "details": conn.details if conn else {},
        },
        "affected_missions": affected_missions,
        "notification_id": ntf.id,
    }


def update_field_report(
    db: Session,
    incident_id: str,
    report_id: str,
    verification_status: Optional[str] = None,
    summary: Optional[str] = None,
    actor_role: str = "operator",
) -> Optional[Dict[str, Any]]:
    fr = db.get(FieldReport, report_id)
    if not fr or fr.incident_id != incident_id:
        return None
    if verification_status is not None:
        fr.verification_status = verification_status
    if summary is not None:
        fr.summary = summary
    record_audit(
        db,
        "field_report_updated",
        "FieldReport",
        fr.id,
        incident_id,
        actor_role,
        {"verification_status": fr.verification_status},
    )
    db.commit()
    db.refresh(fr)
    return {
        "id": fr.id,
        "verification_status": fr.verification_status,
        "summary": fr.summary,
        "report_type": fr.report_type,
    }
