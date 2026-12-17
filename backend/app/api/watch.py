from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import UserRole, get_current_role, require_operator
from app.services import watch_service

router = APIRouter(prefix="/api/watch", tags=["disaster-watch"])


@router.get("/sources")
def get_watch_sources(db: Session = Depends(get_db)):
    return {"sources": watch_service.list_provider_statuses(db)}


@router.get("/alerts")
def get_watch_alerts(
    hazard: Optional[str] = Query(default=None),
    severity: Optional[str] = Query(default=None),
    incident_id: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    items = watch_service.list_official_alerts(
        db, hazard=hazard, severity=severity, incident_id=incident_id, limit=limit
    )
    return {"total": len(items), "items": items}


@router.get("/news")
def get_watch_news(
    hazard: Optional[str] = Query(default=None),
    incident_id: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    items = watch_service.list_news_items(db, hazard=hazard, incident_id=incident_id, limit=limit)
    return {"total": len(items), "items": items}


@router.post("/sync")
async def sync_watch_feeds(
    provider: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator(role)
    try:
        return await watch_service.sync_all_providers(db, provider=provider, actor_role=role.value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
