from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.geospatial import InfrastructureAsset
from app.models.operations import FieldReport, RescueMission, RescueTeam, ResourceInventory
from app.services.command_center.common import load_scoped_incidents, to_utc
from app.services.geometry_utils import geom_to_centroid_lonlat


def extract_numeric_attr(attrs: Optional[dict], keys: Tuple[str, ...]) -> Optional[int]:
    if not attrs:
        return None
    for k in keys:
        val = attrs.get(k)
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            return int(val)
        if isinstance(val, str) and val.isdigit():
            return int(val)
    return None


def get_operations_status(
    db: Session,
    include_demo: bool = True,
    incident_id: Optional[str] = None,
) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    active_incidents = load_scoped_incidents(db, include_demo=include_demo, incident_id=incident_id, active_only=True)
    target_ids = [i.id for i in active_incidents]

    team_stmt = select(RescueTeam)
    asset_stmt = select(InfrastructureAsset).where(InfrastructureAsset.asset_type.in_(["hospital", "shelter"]))
    res_stmt = select(ResourceInventory)
    msn_stmt = select(RescueMission)
    fr_stmt = select(FieldReport).where(FieldReport.report_type == "rescue_needed")

    if target_ids:
        team_stmt = team_stmt.where(RescueTeam.incident_id.in_(target_ids))
        asset_stmt = asset_stmt.where(InfrastructureAsset.incident_id.in_(target_ids))
        res_stmt = res_stmt.where(ResourceInventory.incident_id.in_(target_ids))
        msn_stmt = msn_stmt.where(RescueMission.incident_id.in_(target_ids))
        fr_stmt = fr_stmt.where(FieldReport.incident_id.in_(target_ids))
    elif incident_id:
        team_stmt = team_stmt.where(RescueTeam.incident_id == incident_id)
        asset_stmt = asset_stmt.where(InfrastructureAsset.incident_id == incident_id)
        res_stmt = res_stmt.where(ResourceInventory.incident_id == incident_id)
        msn_stmt = msn_stmt.where(RescueMission.incident_id == incident_id)
        fr_stmt = fr_stmt.where(FieldReport.incident_id == incident_id)

    if not include_demo:
        team_stmt = team_stmt.where(RescueTeam.is_demo.is_(False))
        asset_stmt = asset_stmt.where(InfrastructureAsset.is_demo.is_(False))
        res_stmt = res_stmt.where(ResourceInventory.is_demo.is_(False))
        msn_stmt = msn_stmt.where(RescueMission.is_demo.is_(False))
        fr_stmt = fr_stmt.where(FieldReport.is_demo.is_(False))

    teams = db.execute(team_stmt).scalars().all()
    facilities = db.execute(asset_stmt).scalars().all()
    resources = db.execute(res_stmt).scalars().all()
    missions = db.execute(msn_stmt).scalars().all()
    rescue_reports = db.execute(fr_stmt).scalars().all()

    has_demo = (
        any(t.is_demo for t in teams)
        or any(f.is_demo for f in facilities)
        or any(r.is_demo for r in resources)
        or any(m.is_demo for m in missions)
    )

    team_snapshots = [
        {
            "id": t.id,
            "incident_id": t.incident_id,
            "name": t.name,
            "team_type": t.team_type,
            "status": t.status,
            "capacity": t.capacity,
            "last_reported_coords": geom_to_centroid_lonlat(t.current_geom),
            "last_reported_at": to_utc(t.updated_at),
            "gps_mode": "last_reported_snapshot",
            "is_demo": t.is_demo,
        }
        for t in teams
    ]
    rescue_teams_out = {
        "total_registered": len(teams),
        "available": sum(1 for t in teams if t.status == "available"),
        "deployed": sum(1 for t in teams if t.status in ("deployed", "active")),
        "unavailable": sum(1 for t in teams if t.status in ("unavailable", "offline", "stand_down")),
        "gps_notice": "Live telemetry disabled; displaying last reported database coordinates & timestamps.",
        "teams": team_snapshots,
    }

    hospitals = [f for f in facilities if f.asset_type == "hospital"]
    hosp_caps = [extract_numeric_attr(h.attributes, ("capacity", "beds", "total_beds")) for h in hospitals]
    hosp_cap_vals = [c for c in hosp_caps if c is not None]
    hospitals_out = {
        "total": len(hospitals),
        "operational": sum(1 for h in hospitals if h.operational_status not in ("blocked", "destroyed")),
        "reported_unavailable": sum(1 for h in hospitals if h.operational_status in ("blocked", "destroyed")),
        "capacity_total": sum(hosp_cap_vals) if hosp_cap_vals else None,
        "capacity_status": "available" if hosp_cap_vals else "unavailable",
        "items": [
            {
                "id": h.id,
                "name": h.name,
                "operational_status": h.operational_status,
                "capacity": extract_numeric_attr(h.attributes, ("capacity", "beds", "total_beds")),
                "is_demo": h.is_demo,
            }
            for h in hospitals
        ],
    }

    shelters = [f for f in facilities if f.asset_type == "shelter"]
    shl_caps = [extract_numeric_attr(s.attributes, ("capacity", "max_capacity")) for s in shelters]
    shl_occ = [extract_numeric_attr(s.attributes, ("occupancy", "current_occupancy")) for s in shelters]
    cap_vals = [c for c in shl_caps if c is not None]
    occ_vals = [o for o in shl_occ if o is not None]
    total_cap = sum(cap_vals) if cap_vals else None
    total_occ = sum(occ_vals) if occ_vals else None
    avail_cap = max(0, total_cap - total_occ) if (total_cap is not None and total_occ is not None) else None
    shelters_out = {
        "total": len(shelters),
        "active_shelters": sum(1 for s in shelters if s.operational_status not in ("blocked", "destroyed")),
        "total_capacity": total_cap,
        "occupancy": total_occ,
        "available_capacity": avail_cap,
        "capacity_status": "available" if total_cap is not None else "unavailable",
        "items": [
            {
                "id": s.id,
                "name": s.name,
                "operational_status": s.operational_status,
                "capacity": extract_numeric_attr(s.attributes, ("capacity", "max_capacity")),
                "occupancy": extract_numeric_attr(s.attributes, ("occupancy", "current_occupancy")),
                "is_demo": s.is_demo,
            }
            for s in shelters
        ],
    }

    def _empty_bucket() -> Dict[str, Any]:
        return {"available": 0, "allocated": 0, "remaining": 0, "items_count": 0}

    buckets = {
        "rescue_boats": _empty_bucket(),
        "ambulances": _empty_bucket(),
        "emergency_vehicles": _empty_bucket(),
        "medical_supplies": _empty_bucket(),
        "food_and_water": _empty_bucket(),
    }
    raw_items: List[Dict[str, Any]] = []
    for r in resources:
        rem = max(0, r.available_quantity - r.allocated_quantity)
        raw_items.append({
            "id": r.id,
            "incident_id": r.incident_id,
            "resource_type": r.resource_type,
            "unit": r.unit,
            "available_quantity": r.available_quantity,
            "allocated_quantity": r.allocated_quantity,
            "remaining_quantity": rem,
            "location_name": r.location_name,
            "requires_human_review": r.requires_human_review,
            "is_demo": r.is_demo,
        })
        rt = r.resource_type.lower()
        target_bucket = None
        if "boat" in rt:
            target_bucket = "rescue_boats"
        elif "ambulance" in rt:
            target_bucket = "ambulances"
        elif any(k in rt for k in ("vehicle", "truck", "helicopter", "transport")):
            target_bucket = "emergency_vehicles"
        elif any(k in rt for k in ("medical", "med", "kit", "oxygen", "first_aid")):
            target_bucket = "medical_supplies"
        elif any(k in rt for k in ("food", "water", "ration", "relief_pack")):
            target_bucket = "food_and_water"

        if target_bucket:
            b = buckets[target_bucket]
            b["available"] += r.available_quantity
            b["allocated"] += r.allocated_quantity
            b["remaining"] += rem
            b["items_count"] += 1

    resources_out = {
        "total_records": len(resources),
        "requires_human_review": True,
        "categories": buckets,
        "items": raw_items,
    }

    pending_missions = [m for m in missions if m.status == "planned"]
    assigned_missions = [m for m in missions if m.status in ("dispatched", "active", "rerouted")]
    completed_missions = [m for m in missions if m.status == "completed"]
    high_pri_missions = [
        m for m in missions if m.priority_level in ("high", "critical") and m.status != "completed"
    ]
    rescue_requests_out = {
        "total": len(missions) + len(rescue_reports),
        "pending": len(pending_missions) + len(rescue_reports),
        "high_priority": len(high_pri_missions) + len(rescue_reports),
        "assigned": len(assigned_missions),
        "completed": len(completed_missions),
        "field_rescue_reports": len(rescue_reports),
    }

    return {
        "generated_at": now,
        "has_demo_data": has_demo,
        "rescue_teams": rescue_teams_out,
        "hospitals": hospitals_out,
        "relief_shelters": shelters_out,
        "resources": resources_out,
        "rescue_requests": rescue_requests_out,
    }
