"""
Thin orchestrator & backward-compatible public API for Incident services.
Delegates implementation to `app.services.incidents.*` while preserving
repository summary aggregations, dashboard cache invalidation, and test patch hooks.
"""
from typing import Optional
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.incident import AuditLog, DisasterIncident
from app.models.operations import FieldReport, RescueMission
from app.repositories import GeospatialRepository
from app.schemas.incident import (
    IncidentCreate,
    IncidentOut,
    IncidentSummaryStats,
    IncidentUpdate,
)
from app.services.cache_service import invalidate_dashboard_cache
from app.services.incidents.aois_and_logs import (
    create_aoi,
    get_incident_timeline,
    list_aois,
    list_audit_logs,
    list_notifications,
    list_processing_jobs,
    mark_notification_read,
)
from app.services.incidents.crud import (
    create_incident_impl,
    delete_incident_impl,
    get_data_availability,
    get_incident,
    list_incidents,
    record_audit_impl,
    serialize_incident,
    update_incident_impl,
)
from app.services.incidents.feature_detail import get_feature_detail
from app.services.incidents.geojson_layers import get_layer_geojson


def record_audit(
    db: Session,
    action: str,
    entity_type: str,
    entity_id: Optional[str] = None,
    incident_id: Optional[str] = None,
    actor_role: str = "operator",
    details: Optional[dict] = None,
    user_id: Optional[str] = None,
) -> AuditLog:
    return record_audit_impl(
        db=db,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        incident_id=incident_id,
        actor_role=actor_role,
        details=details,
        user_id=user_id,
    )


def create_incident(db: Session, payload: IncidentCreate, actor_role: str = "operator") -> IncidentOut:
    return create_incident_impl(
        db=db,
        payload=payload,
        actor_role=actor_role,
        invalidate_cache_fn=lambda: invalidate_dashboard_cache(),
    )


def update_incident(
    db: Session,
    incident_id: str,
    payload: IncidentUpdate,
    actor_role: str = "operator",
) -> Optional[IncidentOut]:
    return update_incident_impl(
        db=db,
        incident_id=incident_id,
        payload=payload,
        actor_role=actor_role,
        invalidate_cache_fn=lambda: invalidate_dashboard_cache(),
    )


def delete_incident(
    db: Session,
    incident_id: str,
    actor_role: str = "operator",
) -> bool:
    return delete_incident_impl(
        db=db,
        incident_id=incident_id,
        actor_role=actor_role,
        invalidate_cache_fn=lambda: invalidate_dashboard_cache(),
    )


def get_incident_summary_stats(db: Session, incident_id: str) -> Optional[IncidentSummaryStats]:
    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        return None

    geo_repo = GeospatialRepository(db)
    flood_res = geo_repo.get_latest_flood_result(incident_id)
    asset_counts = geo_repo.get_asset_summary_counts(incident_id)
    road_counts = geo_repo.get_road_summary_counts(incident_id)
    stl_counts = geo_repo.get_settlement_summary_counts(incident_id)
    pop_res = geo_repo.get_latest_population_exposure(incident_id)

    missions_count = db.execute(
        select(func.count()).where(
            RescueMission.incident_id == incident_id,
            RescueMission.status.in_(["planned", "dispatched", "active", "rerouted"]),
        )
    ).scalar() or 0
    field_reports_count = db.execute(
        select(func.count()).where(FieldReport.incident_id == incident_id)
    ).scalar() or 0

    has_flood = flood_res is not None and flood_res.status == "completed"
    buildings_exposed = asset_counts["buildings_exposed"] if has_flood else None
    roads_exposed = road_counts["roads_exposed"] if has_flood else None
    settlements_isolated = (
        stl_counts["settlements_isolated"] if stl_counts["has_isolation"] else None
    )

    return IncidentSummaryStats(
        incident_id=inc.id,
        is_demo=inc.is_demo,
        data_role=inc.data_role,
        analysis_status=flood_res.status if flood_res else inc.analysis_status,
        flood_area_km2=flood_res.total_area_km2 if flood_res else None,
        flood_status=flood_res.status if flood_res else "Not analyzed",
        buildings_total=asset_counts["buildings_total"],
        buildings_exposed=buildings_exposed,
        roads_total=road_counts["roads_total"],
        roads_exposed=roads_exposed,
        roads_blocked=road_counts["roads_blocked"],
        bridges_total=asset_counts["bridges_total"],
        bridges_blocked=asset_counts["bridges_blocked"],
        settlements_total=stl_counts["settlements_total"],
        settlements_isolated=settlements_isolated,
        hospitals_total=asset_counts["hospitals_total"],
        shelters_total=asset_counts["shelters_total"],
        population_exposed=pop_res.total_exposed if pop_res and pop_res.status == "completed" else None,
        population_status=pop_res.status if pop_res else "Unavailable",
        population_methodology=pop_res.methodology if pop_res else None,
        active_missions=missions_count,
        field_reports_count=field_reports_count,
        last_updated=inc.updated_at,
    )


__all__ = [
    "create_aoi",
    "create_incident",
    "delete_incident",
    "get_data_availability",
    "get_feature_detail",
    "get_incident",
    "get_incident_summary_stats",
    "get_incident_timeline",
    "get_layer_geojson",
    "list_aois",
    "list_audit_logs",
    "list_incidents",
    "list_notifications",
    "list_processing_jobs",
    "mark_notification_read",
    "record_audit",
    "serialize_incident",
    "update_incident",
]
