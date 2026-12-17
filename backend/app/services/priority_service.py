from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.geospatial import Settlement
from app.models.incident import DisasterIncident, new_id
from app.models.operations import FieldReport, PriorityAssessment

DEFAULT_WEIGHTS = {
    "flood_exposure": 0.35,
    "road_isolation": 0.35,
    "facility_deficit": 0.15,
    "field_urgency": 0.15,
}


def compute_priority_scores(
    db: Session,
    incident_id: str,
    weights: Optional[Dict[str, float]] = None,
) -> List[Dict[str, Any]]:
    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        raise ValueError("Incident not found.")

    w = dict(DEFAULT_WEIGHTS)
    if weights:
        w.update(weights)
    total_w = sum(w.values()) or 1.0
    w = {k: round(v / total_w, 4) for k, v in w.items()}

    settlements = db.execute(select(Settlement).where(Settlement.incident_id == incident_id)).scalars().all()
    reports = db.execute(select(FieldReport).where(FieldReport.incident_id == incident_id)).scalars().all()

    scored: List[Dict[str, Any]] = []
    now = datetime.now(timezone.utc)

    for stl in settlements:
        exp_raw = 100.0 if stl.exposure_status == "potentially_exposed" else 20.0
        iso_raw = 100.0 if stl.isolation_status == "isolated" else 15.0
        fac_raw = 75.0 if stl.settlement_type in ("village", "hamlet") else 35.0
        urgency_hits = sum(
            1 for r in reports if stl.name.lower() in (r.summary or "").lower()
        )
        fld_raw = min(100.0, 25.0 + urgency_hits * 35.0) if urgency_hits > 0 else 15.0

        breakdown = {
            "flood_exposure": round(exp_raw * w["flood_exposure"], 2),
            "road_isolation": round(iso_raw * w["road_isolation"], 2),
            "facility_deficit": round(fac_raw * w["facility_deficit"], 2),
            "field_urgency": round(fld_raw * w["field_urgency"], 2),
        }
        total_score = round(sum(breakdown.values()), 2)
        stl.priority_score = total_score
        scored.append({
            "settlement_id": stl.id,
            "settlement_name": stl.name,
            "total_score": total_score,
            "factor_breakdown": breakdown,
            "weights_used": w,
        })

    scored.sort(key=lambda x: x["total_score"], reverse=True)

    # Replace previous assessment snapshot
    old = db.execute(
        select(PriorityAssessment).where(PriorityAssessment.incident_id == incident_id)
    ).scalars().all()
    for o in old:
        db.delete(o)
    db.flush()

    out = []
    for idx, item in enumerate(scored, start=1):
        pa = PriorityAssessment(
            id=new_id("pri"),
            incident_id=incident_id,
            settlement_id=item["settlement_id"],
            settlement_name=item["settlement_name"],
            total_score=item["total_score"],
            rank=idx,
            factor_breakdown=item["factor_breakdown"],
            weights_used=item["weights_used"],
            is_demo=inc.is_demo,
            computed_at=now,
        )
        db.add(pa)
        out.append({**item, "rank": idx, "is_demo": inc.is_demo})

    db.commit()
    return out


def list_priority_assessments(db: Session, incident_id: str) -> List[Dict[str, Any]]:
    rows = db.execute(
        select(PriorityAssessment)
        .where(PriorityAssessment.incident_id == incident_id)
        .order_by(PriorityAssessment.rank)
    ).scalars().all()
    return [
        {
            "id": r.id,
            "settlement_id": r.settlement_id,
            "settlement_name": r.settlement_name,
            "total_score": r.total_score,
            "rank": r.rank,
            "factor_breakdown": r.factor_breakdown,
            "weights_used": r.weights_used,
            "is_demo": r.is_demo,
            "computed_at": r.computed_at.isoformat(),
        }
        for r in rows
    ]
