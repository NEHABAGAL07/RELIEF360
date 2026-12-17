from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import UserRole, get_current_role, require_operator, require_operator_or_field_team
from app.services import archive_service, geocoding_service

router = APIRouter(tags=["explore-and-geocoding"])


@router.get("/api/geocoding/search")
async def geocoding_search(
    q: str = Query(..., min_length=1, max_length=200),
    country_codes: str = Query(default="in", max_length=20),
    limit: int = Query(default=8, ge=1, le=20),
    db: Session = Depends(get_db),
):
    return await geocoding_service.search_places(db, q=q, country_codes=country_codes, limit=limit)


@router.get("/api/places/{place_id}")
def get_place(place_id: str, db: Session = Depends(get_db)):
    place = geocoding_service.get_place_by_id(db, place_id)
    if not place:
        raise HTTPException(status_code=404, detail="Place not found.")
    return place


@router.post("/api/archive/seed-historical")
def seed_historical(
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator(role)
    added = archive_service.seed_historical_reference_records(db)
    return {"added": added}


@router.post("/api/archive/ingest/usgs")
async def ingest_usgs(
    min_magnitude: float = Query(default=4.5, ge=2.5, le=9.0),
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator(role)
    return await archive_service.ingest_usgs_india_earthquakes(db, min_magnitude=min_magnitude, actor_role=role.value)


@router.get("/api/saved-incidents")
def get_saved_incidents(db: Session = Depends(get_db)):
    return {"incident_ids": archive_service.list_saved_incident_ids(db)}


@router.post("/api/saved-incidents/{incident_id}/toggle")
def toggle_saved_incident(
    incident_id: str,
    note: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator_or_field_team(role)
    try:
        return archive_service.toggle_saved_incident(db, incident_id=incident_id, note=note)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
