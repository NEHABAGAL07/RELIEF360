from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from geoalchemy2.shape import from_shape
from shapely.geometry import Point
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.incident import AppNotification, DisasterIncident, new_id
from app.models.operations import RescueMission, RescueTeam
from app.repositories import OperationsRepository, transactional
from app.services.cache_service import invalidate_dashboard_cache
from app.services.geometry_utils import geom_to_centroid_lonlat
from app.services.incident_service import record_audit
from app.services.realtime_service import ws_hub


def _serialize_team(t: RescueTeam) -> Dict[str, Any]:
    return {
        "id": t.id,
        "name": t.name,
        "team_type": t.team_type,
        "status": t.status,
        "capacity": t.capacity,
        "location": geom_to_centroid_lonlat(t.current_geom),
        "is_demo": t.is_demo,
        "updated_at": t.updated_at.isoformat(),
    }


def _serialize_mission(m: RescueMission) -> Dict[str, Any]:
    return {
        "id": m.id,
        "title": m.title,
        "target_settlement_id": m.target_settlement_id,
        "assigned_team_id": m.assigned_team_id,
        "priority_level": m.priority_level,
        "status": m.status,
        "route_status": m.route_status,
        "notes": m.notes,
        "is_demo": m.is_demo,
        "updated_at": m.updated_at.isoformat(),
    }


def list_teams(db: Session, incident_id: str) -> List[Dict[str, Any]]:
    rows = OperationsRepository(db).list_teams(incident_id)
    return [_serialize_team(t) for t in rows]


def create_team(
    db: Session,
    incident_id: str,
    name: str,
    team_type: str = "NDRF/SDRF",
    capacity: Optional[int] = None,
    lat: Optional[float] = None,
    lon: Optional[float] = None,
    actor_role: str = "operator",
) -> Dict[str, Any]:
    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        raise ValueError("Incident not found.")
    geom = from_shape(Point(lon, lat), srid=4326) if (lat is not None and lon is not None) else None
    t = RescueTeam(
        id=new_id("team"),
        incident_id=incident_id,
        name=name,
        team_type=team_type,
        status="available",
        capacity=capacity,
        current_geom=geom,
        is_demo=inc.is_demo,
    )
    db.add(t)
    record_audit(db, "team_created", "RescueTeam", t.id, incident_id, actor_role, {"name": name})
    db.commit()
    invalidate_dashboard_cache()
    db.refresh(t)
    return _serialize_team(t)


def update_team(
    db: Session,
    incident_id: str,
    team_id: str,
    status: Optional[str] = None,
    capacity: Optional[int] = None,
    lat: Optional[float] = None,
    lon: Optional[float] = None,
    actor_role: str = "field_team",
) -> Optional[Dict[str, Any]]:
    t = db.get(RescueTeam, team_id)
    if not t or t.incident_id != incident_id:
        return None
    if status is not None:
        t.status = status
    if capacity is not None:
        t.capacity = capacity
    if lat is not None and lon is not None:
        t.current_geom = from_shape(Point(lon, lat), srid=4326)
    t.updated_at = datetime.now(timezone.utc)
    record_audit(
        db,
        "team_updated",
        "RescueTeam",
        t.id,
        incident_id,
        actor_role,
        {"status": t.status, "has_location": lat is not None and lon is not None},
    )
    db.commit()
    db.refresh(t)
    out = _serialize_team(t)
    ws_hub.emit_sync("team_updated", out, incident_id=incident_id)
    return out


def list_missions(db: Session, incident_id: str) -> List[Dict[str, Any]]:
    rows = OperationsRepository(db).list_missions(incident_id)
    return [_serialize_mission(m) for m in rows]


def create_mission(
    db: Session,
    incident_id: str,
    title: str,
    target_settlement_id: Optional[str] = None,
    assigned_team_id: Optional[str] = None,
    priority_level: str = "high",
    notes: Optional[str] = None,
    actor_role: str = "operator",
) -> Dict[str, Any]:
    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        raise ValueError("Incident not found.")
    m = RescueMission(
        id=new_id("msn"),
        incident_id=incident_id,
        title=title,
        target_settlement_id=target_settlement_id,
        assigned_team_id=assigned_team_id,
        priority_level=priority_level,
        status="dispatched" if assigned_team_id else "planned",
        route_status="available",
        notes=notes,
        is_demo=inc.is_demo,
    )
    db.add(m)
    record_audit(db, "mission_created", "RescueMission", m.id, incident_id, actor_role, {"title": title})
    db.commit()
    db.refresh(m)
    out = _serialize_mission(m)
    ws_hub.emit_sync("mission_created", out, incident_id=incident_id)
    return out


def update_mission(
    db: Session,
    incident_id: str,
    mission_id: str,
    status: Optional[str] = None,
    assigned_team_id: Optional[str] = None,
    priority_level: Optional[str] = None,
    route_status: Optional[str] = None,
    notes: Optional[str] = None,
    actor_role: str = "operator",
) -> Optional[Dict[str, Any]]:
    m = db.get(RescueMission, mission_id)
    if not m or m.incident_id != incident_id:
        return None
    old_status = m.status
    if status is not None:
        m.status = status
    if assigned_team_id is not None:
        m.assigned_team_id = assigned_team_id
        if status is None and m.status == "planned":
            m.status = "dispatched"
    if priority_level is not None:
        m.priority_level = priority_level
    if route_status is not None:
        m.route_status = route_status
    if notes is not None:
        m.notes = notes
    m.updated_at = datetime.now(timezone.utc)

    record_audit(
        db,
        "mission_updated",
        "RescueMission",
        m.id,
        incident_id,
        actor_role,
        {"old_status": old_status, "new_status": m.status, "assigned_team_id": m.assigned_team_id},
    )
    if status is not None and status != old_status:
        db.add(
            AppNotification(
                id=new_id("ntf"),
                incident_id=incident_id,
                target_role="operator",
                severity="info",
                title=f"Mission Status: {m.status}",
                message=f"Mission '{m.title}' changed from '{old_status}' to '{m.status}'.",
                metadata_json={"mission_id": m.id, "old_status": old_status, "new_status": m.status},
            )
        )
    db.commit()
    invalidate_dashboard_cache()
    db.refresh(m)
    out = _serialize_mission(m)
    ws_hub.emit_sync("mission_status_changed", out, incident_id=incident_id)
    return out
