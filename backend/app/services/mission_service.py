from typing import Any, Dict, List, Optional
from geoalchemy2.shape import from_shape
from shapely.geometry import Point
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.incident import DisasterIncident, new_id
from app.models.operations import RescueMission, RescueTeam
from app.services.incident_service import record_audit


def list_teams(db: Session, incident_id: str) -> List[Dict[str, Any]]:
    rows = db.execute(select(RescueTeam).where(RescueTeam.incident_id == incident_id)).scalars().all()
    return [
        {
            "id": t.id,
            "name": t.name,
            "team_type": t.team_type,
            "status": t.status,
            "capacity": t.capacity,
            "is_demo": t.is_demo,
            "updated_at": t.updated_at.isoformat(),
        }
        for t in rows
    ]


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
    db.refresh(t)
    return {
        "id": t.id,
        "name": t.name,
        "team_type": t.team_type,
        "status": t.status,
        "capacity": t.capacity,
        "is_demo": t.is_demo,
        "updated_at": t.updated_at.isoformat(),
    }


def list_missions(db: Session, incident_id: str) -> List[Dict[str, Any]]:
    rows = db.execute(
        select(RescueMission)
        .where(RescueMission.incident_id == incident_id)
        .order_by(desc(RescueMission.updated_at))
    ).scalars().all()
    return [
        {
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
        for m in rows
    ]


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
    return list_missions(db, incident_id)[0]
