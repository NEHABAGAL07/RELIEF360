from datetime import datetime, timezone
import io
from typing import Any, Dict, List, Optional
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.incident import DisasterIncident, new_id
from app.models.operations import FieldReport, OfficialAlert, RescueMission, SituationReport
from app.services import (
    flood_analysis_service,
    incident_service,
    priority_service,
    resource_service,
)


def generate_situation_report(
    db: Session,
    incident_id: str,
    title: Optional[str] = None,
    report_kind: str = "operational",
    actor_role: str = "operator",
) -> SituationReport:
    """
    Generate a factual government-style situation report strictly from verified
    database records. Unknown or uncomputed metrics stay explicitly 'Unavailable' or 'Not analyzed'.
    """
    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        raise ValueError("Incident not found.")

    impact = flood_analysis_service.get_detailed_impact_summary(db, incident_id) or {}
    availability = incident_service.get_data_availability(db, incident_id)
    priorities = priority_service.list_priority_assessments(db, incident_id)
    resources = resource_service.recommend_allocations(db, incident_id)
    missions = db.execute(
        select(RescueMission).where(RescueMission.incident_id == incident_id)
    ).scalars().all()
    reports = db.execute(
        select(FieldReport)
        .where(FieldReport.incident_id == incident_id)
        .order_by(desc(FieldReport.created_at))
        .limit(10)
    ).scalars().all()
    alerts = db.execute(
        select(OfficialAlert)
        .where(OfficialAlert.incident_id == incident_id)
        .order_by(desc(OfficialAlert.retrieved_at))
        .limit(10)
    ).scalars().all()

    now = datetime.now(timezone.utc)
    kind = "demo" if inc.is_demo else report_kind
    content: Dict[str, Any] = {
        "incident": {
            "id": inc.id,
            "name": inc.name,
            "hazard_type": inc.hazard_type,
            "mode": inc.mode,
            "status": inc.status,
            "severity": inc.severity or "Unspecified",
            "state": inc.state,
            "district": inc.district,
            "is_demo": inc.is_demo,
            "data_role": inc.data_role,
        },
        "data_availability": availability.model_dump() if availability else {},
        "impact_summary": impact,
        "top_priority_settlements": priorities[:5],
        "missions": [
            {
                "id": m.id,
                "title": m.title,
                "status": m.status,
                "route_status": m.route_status,
                "priority_level": m.priority_level,
            }
            for m in missions
        ],
        "recent_field_reports": [
            {
                "id": fr.id,
                "reporter_name": fr.reporter_name,
                "report_type": fr.report_type,
                "summary": fr.summary,
                "verification_status": fr.verification_status,
                "created_at": fr.created_at.isoformat(),
            }
            for fr in reports
        ],
        "official_alerts": [
            {
                "id": a.id,
                "headline": a.headline,
                "issuer": a.issuer,
                "severity": a.severity,
            }
            for a in alerts
        ],
        "resource_advisory": resources,
        "disclaimers": [
            "DEMO DATA ONLY — Synthetic scenario for verification."
            if inc.is_demo
            else "All figures reflect verified backend records as of generation timestamp.",
            "Exposure indicates proximity to mapped hazard extent; confirmed structural damage requires field verification.",
        ],
    }

    rpt = SituationReport(
        id=new_id("rpt"),
        incident_id=incident_id,
        title=title or f"SITREP — {inc.name}",
        report_status="DRAFT",
        report_kind=kind,
        incident_version=inc.version,
        content_json=content,
        generated_at=now,
        is_demo=inc.is_demo,
    )
    db.add(rpt)
    incident_service.record_audit(
        db,
        action="situation_report_generated",
        entity_type="SituationReport",
        entity_id=rpt.id,
        incident_id=incident_id,
        actor_role=actor_role,
        details={"title": rpt.title, "is_demo": rpt.is_demo},
    )
    db.commit()
    db.refresh(rpt)
    return rpt


def list_situation_reports(db: Session, incident_id: str) -> List[SituationReport]:
    return (
        db.execute(
            select(SituationReport)
            .where(SituationReport.incident_id == incident_id)
            .order_by(desc(SituationReport.generated_at))
        )
        .scalars()
        .all()
    )


def review_situation_report(
    db: Session,
    incident_id: str,
    report_id: str,
    reviewed_by: str,
    actor_role: str = "operator",
) -> Optional[SituationReport]:
    rpt = db.get(SituationReport, report_id)
    if not rpt or rpt.incident_id != incident_id:
        return None
    rpt.report_status = "REVIEWED"
    rpt.reviewed_by = reviewed_by
    incident_service.record_audit(
        db,
        action="situation_report_reviewed",
        entity_type="SituationReport",
        entity_id=rpt.id,
        incident_id=incident_id,
        actor_role=actor_role,
        details={"reviewed_by": reviewed_by},
    )
    db.commit()
    db.refresh(rpt)
    return rpt


def render_situation_report_pdf(rpt: SituationReport) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4)
    styles = getSampleStyleSheet()
    story = []

    c = rpt.content_json or {}
    inc = c.get("incident", {})
    impact = c.get("impact_summary", {})
    flood = impact.get("flood_analysis", {})
    pop = impact.get("population", {})
    roads = impact.get("roads", {})

    banner = "[DEMO DATA] " if rpt.is_demo else ""
    story.append(Paragraph(f"{banner}{rpt.title}", styles["Title"]))
    story.append(
        Paragraph(
            f"Status: {rpt.report_status} | Generated: {rpt.generated_at.isoformat()} | Incident Version: {rpt.incident_version}",
            styles["Normal"],
        )
    )
    story.append(Spacer(1, 10))

    story.append(Paragraph("1. Incident Overview", styles["Heading2"]))
    story.append(
        Paragraph(
            f"Hazard: {inc.get('hazard_type', 'N/A')} | State/District: {inc.get('state') or 'N/A'} / {inc.get('district') or 'N/A'} | Severity: {inc.get('severity', 'Unspecified')}",
            styles["Normal"],
        )
    )
    story.append(Spacer(1, 8))

    story.append(Paragraph("2. Flood & Infrastructure Impact", styles["Heading2"]))
    flood_area = flood.get("total_area_km2")
    pop_val = pop.get("total_exposed") if pop.get("status") == "completed" else "Unavailable"
    story.append(
        Paragraph(
            f"Flood Status: {flood.get('status', 'Not analyzed')} | Mapped Flood Area: {f'{flood_area} km2' if flood_area is not None else 'Not analyzed'} | Population Exposure: {pop_val}",
            styles["Normal"],
        )
    )
    story.append(
        Paragraph(
            f"Road Segments: {roads.get('total_segments', 0)} total, {roads.get('blocked_or_destroyed', 0)} blocked/destroyed",
            styles["Normal"],
        )
    )
    story.append(Spacer(1, 8))

    story.append(Paragraph("3. Priority Settlements & Active Missions", styles["Heading2"]))
    for p in c.get("top_priority_settlements", []):
        story.append(
            Paragraph(
                f"#{p.get('rank')} {p.get('settlement_name')} — Score: {p.get('total_score')}",
                styles["Normal"],
            )
        )
    for m in c.get("missions", []):
        story.append(
            Paragraph(
                f"Mission: {m.get('title')} [{m.get('status')} | Route: {m.get('route_status')}]",
                styles["Normal"],
            )
        )
    story.append(Spacer(1, 8))

    story.append(Paragraph("4. Data Integrity & Disclaimers", styles["Heading2"]))
    for d in c.get("disclaimers", []):
        story.append(Paragraph(f"- {d}", styles["Normal"]))

    doc.build(story)
    return buf.getvalue()
