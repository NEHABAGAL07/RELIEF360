from typing import Any, Dict, List, Optional
from geoalchemy2.shape import from_shape, to_shape
from pyproj import Geod
from shapely.geometry import Point
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.geospatial import PopulationExposure, Settlement
from app.models.incident import DisasterIncident, new_id
from app.models.operations import (
    PriorityAssessment,
    RescueRoute,
    ResourceAllocation,
    ResourceInventory,
)
from app.repositories import OperationsRepository, transactional
from app.services.geometry_utils import geom_to_centroid_lonlat
from app.services.incident_service import record_audit
from app.services.privacy_service import hash_contact, mask_contact

_GEOD = Geod(ellps="WGS84")

SEVERITY_MULTIPLIER = {
    "critical": 1.0,
    "high": 0.85,
    "moderate": 0.65,
    "low": 0.45,
}


def _settlement_distance_km(stl: Settlement, inc: DisasterIncident) -> Optional[float]:
    if not stl.geom or not inc.centroid_geom:
        return None
    p1 = to_shape(stl.geom).centroid
    p2 = to_shape(inc.centroid_geom).centroid
    _, _, dist_m = _GEOD.inv(p1.x, p1.y, p2.x, p2.y)
    return round(abs(dist_m) / 1000.0, 2)


def _match_resource_for_need(resource_type: str, is_isolated: bool, is_exposed: bool) -> tuple[bool, str]:
    rt = resource_type.lower()
    if any(k in rt for k in ("boat", "watercraft", "inflatable")):
        if is_isolated or is_exposed:
            return True, "Watercraft prioritized for flood-isolated or exposed settlements where roads are impassable."
        return False, "Roads remain open; reserve boats for isolated zones."
    if any(k in rt for k in ("ambulance", "vehicle", "truck")):
        if not is_isolated:
            return True, "Road corridor remains passable for wheeled medical/relief vehicles."
        return False, "Road access cut off; wheeled dispatch requires boat/air transfer."
    if any(k in rt for k in ("medical", "kit", "food", "water", "drinking", "shelter", "tent", "team")):
        return True, "Essential survival/rescue supply matched to priority need."
    return True, "Available inventory item matched to settlement priority."


def _serialize_resource(r: ResourceInventory) -> Dict[str, Any]:
    return {
        "id": r.id,
        "resource_type": r.resource_type,
        "unit": r.unit,
        "available_quantity": r.available_quantity,
        "allocated_quantity": r.allocated_quantity,
        "remaining_quantity": max(0, r.available_quantity - r.allocated_quantity),
        "location_name": r.location_name,
        "is_decision_support": r.is_decision_support,
        "requires_human_review": r.requires_human_review,
        "is_demo": r.is_demo,
    }


def list_resources(db: Session, incident_id: str) -> List[Dict[str, Any]]:
    rows = OperationsRepository(db).list_resources(incident_id)
    return [_serialize_resource(r) for r in rows]


def upsert_resource(
    db: Session,
    incident_id: str,
    resource_type: str,
    unit: str,
    available_quantity: int,
    allocated_quantity: int,
    location_name: str,
    actor_role: str = "operator",
) -> Dict[str, Any]:
    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        raise ValueError("Incident not found.")

    clean_type = resource_type.strip()
    clean_location = location_name.strip()
    ops_repo = OperationsRepository(db)

    with transactional(db):
        existing = ops_repo.find_resource_by_key(incident_id, clean_type, clean_location)
        if existing:
            existing.unit = unit.strip()
            existing.available_quantity = available_quantity
            existing.allocated_quantity = allocated_quantity
            rec = existing
        else:
            rec = ResourceInventory(
                id=new_id("res"),
                incident_id=incident_id,
                resource_type=clean_type,
                unit=unit.strip(),
                available_quantity=available_quantity,
                allocated_quantity=allocated_quantity,
                location_name=clean_location,
                is_decision_support=True,
                requires_human_review=True,
                is_demo=inc.is_demo,
            )
            db.add(rec)

        db.flush()
        record_audit(
            db,
            action="resource_inventory_updated",
            entity_type="ResourceInventory",
            entity_id=rec.id,
            incident_id=incident_id,
            actor_role=actor_role,
            details={"resource_type": clean_type, "available": available_quantity},
        )
    db.refresh(rec)
    return _serialize_resource(rec)


def allocate_resource(
    db: Session,
    incident_id: str,
    resource_id: str,
    quantity: int,
    target_settlement_id: Optional[str] = None,
    notes: Optional[str] = None,
    actor_role: str = "operator",
    mission_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Atomically allocate inventory stock via conditional SQL update and persist a
    ResourceAllocation audit ledger row in the same transaction.
    """
    ops_repo = OperationsRepository(db)
    with transactional(db):
        rec, alloc = ops_repo.allocate_resource_atomic(
            incident_id=incident_id,
            resource_id=resource_id,
            quantity=quantity,
            allocated_by=actor_role,
            target_settlement_id=target_settlement_id,
            mission_id=mission_id,
            notes=notes,
        )
        record_audit(
            db,
            action="resource_allocated",
            entity_type="ResourceInventory",
            entity_id=rec.id,
            incident_id=incident_id,
            actor_role=actor_role,
            details={
                "allocation_id": str(alloc.id),
                "resource_type": rec.resource_type,
                "quantity": quantity,
                "target_settlement_id": target_settlement_id,
                "mission_id": mission_id,
                "notes": notes,
            },
        )
    db.refresh(rec)
    out = _serialize_resource(rec)
    out["allocation_id"] = str(alloc.id)
    return out


def list_resource_allocations(
    db: Session,
    incident_id: str,
    status: Optional[str] = None,
    limit: int = 100,
) -> List[Dict[str, Any]]:
    rows = OperationsRepository(db).list_resource_allocations(incident_id, status=status, limit=limit)
    return [
        {
            "id": str(a.id),
            "resource_id": a.resource_id,
            "incident_id": a.incident_id,
            "target_settlement_id": a.target_settlement_id,
            "mission_id": a.mission_id,
            "quantity": a.quantity,
            "allocated_by": a.allocated_by,
            "status": a.status,
            "notes": a.notes,
            "allocated_at": a.allocated_at.isoformat() if a.allocated_at else None,
            "updated_at": a.updated_at.isoformat() if a.updated_at else None,
        }
        for a in rows
    ]


def upsert_shelter_status(
    db: Session,
    incident_id: str,
    asset_id: str,
    *,
    total_capacity: Optional[int] = None,
    current_occupancy: Optional[int] = 0,
    water_supply_status: str = "unknown",
    medical_aid_available: bool = False,
    power_backup: bool = False,
    actor_role: str = "operator",
) -> Dict[str, Any]:
    with transactional(db):
        ss = OperationsRepository(db).upsert_shelter_status(
            incident_id=incident_id,
            asset_id=asset_id,
            total_capacity=total_capacity,
            current_occupancy=current_occupancy,
            water_supply_status=water_supply_status,
            medical_aid_available=medical_aid_available,
            power_backup=power_backup,
            updated_by=actor_role,
        )
        db.flush()
        record_audit(
            db,
            action="shelter_status_updated",
            entity_type="ShelterStatus",
            entity_id=str(ss.id),
            incident_id=incident_id,
            actor_role=actor_role,
            details={"asset_id": asset_id, "occupancy": current_occupancy},
        )
    db.refresh(ss)
    return {
        "id": str(ss.id),
        "asset_id": ss.asset_id,
        "incident_id": ss.incident_id,
        "total_capacity": ss.total_capacity,
        "current_occupancy": ss.current_occupancy,
        "water_supply_status": ss.water_supply_status,
        "medical_aid_available": ss.medical_aid_available,
        "power_backup": ss.power_backup,
        "updated_at": ss.updated_at.isoformat() if ss.updated_at else None,
    }


def list_shelter_statuses(db: Session, incident_id: str) -> List[Dict[str, Any]]:
    rows = OperationsRepository(db).list_shelter_statuses(incident_id)
    return [
        {
            "id": str(ss.id),
            "asset_id": ss.asset_id,
            "incident_id": ss.incident_id,
            "total_capacity": ss.total_capacity,
            "current_occupancy": ss.current_occupancy,
            "water_supply_status": ss.water_supply_status,
            "medical_aid_available": ss.medical_aid_available,
            "power_backup": ss.power_backup,
            "updated_at": ss.updated_at.isoformat() if ss.updated_at else None,
        }
        for ss in rows
    ]


def create_evacuation_request(
    db: Session,
    incident_id: str,
    *,
    headcount: int = 1,
    vulnerable_count: int = 0,
    priority_level: str = "high",
    settlement_id: Optional[str] = None,
    shelter_asset_id: Optional[str] = None,
    mission_id: Optional[str] = None,
    masked_contact: Optional[str] = None,
    vulnerability_tags: Optional[List[str]] = None,
    lat: Optional[float] = None,
    lon: Optional[float] = None,
    actor_role: str = "field_team",
) -> Dict[str, Any]:
    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        raise ValueError("Incident not found.")
    geom = from_shape(Point(lon, lat), srid=4326) if (lat is not None and lon is not None) else None
    safe_masked = mask_contact(masked_contact)
    safe_hash = hash_contact(masked_contact)
    with transactional(db):
        req = OperationsRepository(db).create_evacuation_request(
            incident_id=incident_id,
            headcount=headcount,
            vulnerable_count=vulnerable_count,
            priority_level=priority_level,
            settlement_id=settlement_id,
            shelter_asset_id=shelter_asset_id,
            mission_id=mission_id,
            masked_contact=safe_masked,
            contact_hash=safe_hash,
            vulnerability_tags=vulnerability_tags,
            geom=geom,
            is_demo=inc.is_demo,
        )
        db.flush()
        record_audit(
            db,
            action="evacuation_request_created",
            entity_type="EvacuationRequest",
            entity_id=str(req.id),
            incident_id=incident_id,
            actor_role=actor_role,
            details={"headcount": headcount, "priority_level": priority_level},
        )
    db.refresh(req)
    return {
        "id": str(req.id),
        "incident_id": req.incident_id,
        "settlement_id": req.settlement_id,
        "headcount": req.headcount,
        "vulnerable_count": req.vulnerable_count,
        "priority_level": req.priority_level,
        "status": req.status,
        "coordinates": geom_to_centroid_lonlat(req.geom),
        "created_at": req.created_at.isoformat() if req.created_at else None,
    }


def list_evacuation_requests(
    db: Session, incident_id: str, status: Optional[str] = None, limit: int = 100
) -> List[Dict[str, Any]]:
    rows = OperationsRepository(db).list_evacuation_requests(incident_id, status=status, limit=limit)
    return [
        {
            "id": str(r.id),
            "incident_id": r.incident_id,
            "settlement_id": r.settlement_id,
            "shelter_asset_id": r.shelter_asset_id,
            "mission_id": r.mission_id,
            "headcount": r.headcount,
            "vulnerable_count": r.vulnerable_count,
            "priority_level": r.priority_level,
            "status": r.status,
            "vulnerability_tags": r.vulnerability_tags or [],
            "coordinates": geom_to_centroid_lonlat(r.geom),
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


def recommend_allocations(db: Session, incident_id: str) -> Dict[str, Any]:
    """
    Explainable multi-factor resource allocation advisory ranking settlements by:
    - Incident severity
    - Verified population exposure (when available; never fabricated)
    - Settlement road isolation & flood exposure
    - Route feasibility (road access vs boat/air requirement)
    - Remaining inventory & distance from incident hub
    """
    inc = db.get(DisasterIncident, incident_id)
    resources = list_resources(db, incident_id)
    priorities = db.execute(
        select(PriorityAssessment)
        .where(PriorityAssessment.incident_id == incident_id)
        .order_by(PriorityAssessment.rank)
    ).scalars().all()
    settlements = {
        s.id: s
        for s in db.execute(select(Settlement).where(Settlement.incident_id == incident_id)).scalars().all()
    }
    pop_rec = db.execute(
        select(PopulationExposure)
        .where(PopulationExposure.incident_id == incident_id)
        .order_by(desc(PopulationExposure.processing_timestamp))
    ).scalars().first()
    routes = db.execute(
        select(RescueRoute).where(RescueRoute.incident_id == incident_id)
    ).scalars().all()

    sev_label = (inc.severity or "moderate").lower() if inc else "moderate"
    sev_weight = SEVERITY_MULTIPLIER.get(sev_label, 0.65)
    pop_verified = bool(pop_rec and pop_rec.status == "completed" and pop_rec.total_exposed is not None)

    remaining_pool = {r["id"]: r["remaining_quantity"] for r in resources}
    recommendations = []

    for pa in priorities[:8]:
        stl = settlements.get(pa.settlement_id)
        is_isolated = stl.isolation_status == "isolated" if stl else False
        is_exposed = stl.exposure_status == "potentially_exposed" if stl else False
        dist_km = _settlement_distance_km(stl, inc) if (stl and inc) else None

        stl_routes = [rt for rt in routes if rt.destination_name == pa.settlement_name]
        feasible_routes = [rt for rt in stl_routes if rt.status == "feasible"]
        travel_mode = (
            "Watercraft / Airlift (road access severed)"
            if is_isolated
            else ("Road corridor feasible" if feasible_routes else "Road status unverified — check connectivity")
        )

        rec_items: List[str] = []
        allocations: List[Dict[str, Any]] = []
        for res in resources:
            rem = remaining_pool.get(res["id"], 0)
            if rem <= 0:
                continue
            matched, reason = _match_resource_for_need(res["resource_type"], is_isolated, is_exposed)
            if not matched:
                continue
            # Proportional quantity based on priority rank and remaining pool
            share = max(1, min(rem, round(rem * (0.45 if pa.rank == 1 else 0.25) * sev_weight)))
            if share <= 0:
                continue
            remaining_pool[res["id"]] = rem - share
            rec_items.append(f"{share} {res['unit']} of {res['resource_type']}")
            allocations.append(
                {
                    "resource_id": res["id"],
                    "resource_type": res["resource_type"],
                    "suggested_quantity": share,
                    "unit": res["unit"],
                    "depot": res["location_name"],
                    "rationale": reason,
                }
            )

        pop_note = (
            f"Verified settlement/incident population: {stl.population_estimate}"
            if (stl and stl.population_estimate is not None)
            else (
                f"Incident gridded population exposure: {pop_rec.total_exposed} ({pop_rec.dataset_name})"
                if pop_verified and pop_rec
                else "Population exposure unavailable (no permitted gridded dataset loaded)"
            )
        )

        recommendations.append(
            {
                "settlement_id": pa.settlement_id,
                "settlement_name": pa.settlement_name,
                "priority_rank": pa.rank,
                "priority_score": pa.total_score,
                "suggested_resources": rec_items or ["No suitable unallocated inventory available"],
                "allocations": allocations,
                "explainability": {
                    "incident_severity": sev_label,
                    "isolation_status": stl.isolation_status if stl else "unknown",
                    "exposure_status": stl.exposure_status if stl else "unknown",
                    "travel_feasibility": travel_mode,
                    "distance_from_hub_km": dist_km,
                    "population_evidence": pop_note,
                    "priority_factors": pa.factor_breakdown,
                },
            }
        )

    return {
        "incident_id": incident_id,
        "advisory_label": "DECISION SUPPORT ONLY — Requires authorized human commander review",
        "requires_human_review": True,
        "population_data_verified": pop_verified,
        "recommendations": recommendations,
    }
