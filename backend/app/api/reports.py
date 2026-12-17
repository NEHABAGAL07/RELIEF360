from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import UserRole, get_current_role, require_operator
from app.services import report_service

router = APIRouter(prefix="/api/incidents/{incident_id}/reports", tags=["situation-reports"])


class ReportGenerateRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=255)
    report_kind: str = Field(default="operational", pattern="^(operational|historical_reconstruction|demo)$")


class ReportReviewRequest(BaseModel):
    reviewed_by: str = Field(..., min_length=2, max_length=128)


@router.get("")
def list_reports(incident_id: str, db: Session = Depends(get_db)):
    rows = report_service.list_situation_reports(db, incident_id)
    return [
        {
            "id": r.id,
            "incident_id": r.incident_id,
            "title": r.title,
            "report_status": r.report_status,
            "report_kind": r.report_kind,
            "incident_version": r.incident_version,
            "content_json": r.content_json,
            "generated_at": r.generated_at.isoformat(),
            "reviewed_by": r.reviewed_by,
            "is_demo": r.is_demo,
        }
        for r in rows
    ]


@router.post("/generate", status_code=status.HTTP_201_CREATED)
def generate_report(
    incident_id: str,
    payload: Optional[ReportGenerateRequest] = None,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator(role)
    try:
        r = report_service.generate_situation_report(
            db,
            incident_id=incident_id,
            title=payload.title if payload else None,
            report_kind=payload.report_kind if payload else "operational",
            actor_role=role.value,
        )
        return {
            "id": r.id,
            "incident_id": r.incident_id,
            "title": r.title,
            "report_status": r.report_status,
            "report_kind": r.report_kind,
            "content_json": r.content_json,
            "generated_at": r.generated_at.isoformat(),
            "is_demo": r.is_demo,
        }
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{report_id}/review")
def review_report(
    incident_id: str,
    report_id: str,
    payload: ReportReviewRequest,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator(role)
    r = report_service.review_situation_report(
        db, incident_id=incident_id, report_id=report_id, reviewed_by=payload.reviewed_by, actor_role=role.value
    )
    if not r:
        raise HTTPException(status_code=404, detail="Situation report not found.")
    return {
        "id": r.id,
        "report_status": r.report_status,
        "reviewed_by": r.reviewed_by,
    }


@router.get("/{report_id}/pdf")
def export_report_pdf(incident_id: str, report_id: str, db: Session = Depends(get_db)):
    rows = report_service.list_situation_reports(db, incident_id)
    rpt = next((r for r in rows if r.id == report_id), None)
    if not rpt:
        raise HTTPException(status_code=404, detail="Situation report not found.")
    pdf_bytes = report_service.render_situation_report_pdf(rpt)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="relief360_sitrep_{report_id}.pdf"'},
    )
