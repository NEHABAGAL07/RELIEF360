from typing import Any, Dict, List
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.incident import DisasterIncident, new_id
from app.models.operations import PriorityAssessment, ResourceInventory
from app.services.incident_service import record_audit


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
    rows = db.execute(
        select(ResourceInventory)
        .where(ResourceInventory.incident_id == incident_id)
        .order_by(ResourceInventory.resource_type, ResourceInventory.id)
    ).scalars().all()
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
    existing = db.execute(
        select(ResourceInventory).where(
            ResourceInventory.incident_id == incident_id,
            ResourceInventory.resource_type == clean_type,
            ResourceInventory.location_name == clean_location,
        )
    ).scalars().first()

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

    record_audit(
        db,
        action="resource_inventory_updated",
        entity_type="ResourceInventory",
        entity_id=rec.id,
        incident_id=incident_id,
        actor_role=actor_role,
        details={"resource_type": clean_type, "available": available_quantity},
    )
    db.commit()
    db.refresh(rec)
    return _serialize_resource(rec)


def recommend_allocations(db: Session, incident_id: str) -> Dict[str, Any]:
    resources = list_resources(db, incident_id)
    priorities = db.execute(
        select(PriorityAssessment)
        .where(PriorityAssessment.incident_id == incident_id)
        .order_by(PriorityAssessment.rank)
    ).scalars().all()

    recommendations = []
    for pa in priorities[:5]:
        rec_items = []
        for res in resources:
            rem = res["remaining_quantity"]
            if rem > 0:
                suggest = 1 if pa.rank > 1 else min(2, rem)
                rec_items.append(f"{suggest} {res['unit']} of {res['resource_type']}")
        recommendations.append({
            "settlement_id": pa.settlement_id,
            "settlement_name": pa.settlement_name,
            "priority_rank": pa.rank,
            "priority_score": pa.total_score,
            "suggested_resources": rec_items or ["No unallocated inventory available"],
        })

    return {
        "incident_id": incident_id,
        "advisory_label": "DECISION SUPPORT ONLY — Requires authorized human commander review",
        "requires_human_review": True,
        "recommendations": recommendations,
    }
