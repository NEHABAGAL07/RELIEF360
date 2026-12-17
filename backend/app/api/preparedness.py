from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import UserRole, get_current_role, require_operator
from app.services import preparedness_service

router = APIRouter(tags=["preparedness"])


@router.get("/api/preparedness/vulnerability")
def list_all_vulnerability(
    incident_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    return preparedness_service.list_vulnerability_assessments(db, incident_id=incident_id)


@router.get("/api/incidents/{incident_id}/vulnerability")
def list_incident_vulnerability(incident_id: str, db: Session = Depends(get_db)):
    return preparedness_service.list_vulnerability_assessments(db, incident_id=incident_id)


@router.post("/api/incidents/{incident_id}/vulnerability/compute")
def compute_incident_vulnerability(
    incident_id: str,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator(role)
    try:
        return preparedness_service.compute_dem_vulnerability(db, incident_id, actor_role=role.value)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
