import csv
import io
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import UserRole, get_current_role, require_operator
from app.models.geospatial import Settlement
from app.services import flood_analysis_service, infrastructure_service

router = APIRouter(prefix="/api/incidents/{incident_id}", tags=["impact-and-osm"])


@router.post("/osm/ingest")
async def ingest_osm(
    incident_id: str,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator(role)
    try:
        return await infrastructure_service.ingest_osm_for_incident(db, incident_id, actor_role=role.value)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/impact/recompute")
def recompute_impact(
    incident_id: str,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator(role)
    try:
        return flood_analysis_service.compute_exposure_intersections(db, incident_id, actor_role=role.value)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/flood/progression")
def read_flood_progression(incident_id: str, db: Session = Depends(get_db)):
    data = flood_analysis_service.get_flood_progression(db, incident_id)
    if not data:
        raise HTTPException(status_code=404, detail="Incident not found.")
    return data


@router.get("/impact/summary")
def read_impact_summary(incident_id: str, db: Session = Depends(get_db)):
    data = flood_analysis_service.get_detailed_impact_summary(db, incident_id)
    if not data:
        raise HTTPException(status_code=404, detail="Incident not found.")
    return data


@router.get("/impact/population")
def read_population_exposure(incident_id: str, db: Session = Depends(get_db)):
    data = flood_analysis_service.get_detailed_impact_summary(db, incident_id)
    if not data:
        raise HTTPException(status_code=404, detail="Incident not found.")
    return data["population"]


@router.get("/impact/assets")
def list_impact_assets(
    incident_id: str,
    asset_type: Optional[str] = Query(default=None),
    exposure_status: Optional[str] = Query(default=None),
    limit: int = Query(default=200, ge=1, le=2000),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    return infrastructure_service.list_impact_assets(
        db,
        incident_id,
        asset_type=asset_type,
        exposure_status=exposure_status,
        limit=limit,
        offset=offset,
    )


@router.get("/impact/settlements")
def list_impact_settlements(
    incident_id: str,
    exposure_status: Optional[str] = Query(default=None),
    isolation_status: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    stmt = select(Settlement).where(Settlement.incident_id == incident_id)
    if exposure_status:
        stmt = stmt.where(Settlement.exposure_status == exposure_status)
    if isolation_status:
        stmt = stmt.where(Settlement.isolation_status == isolation_status)
    rows = db.execute(stmt).scalars().all()
    return [
        {
            "id": s.id,
            "name": s.name,
            "settlement_type": s.settlement_type,
            "exposure_status": s.exposure_status,
            "isolation_status": s.isolation_status,
            "population_estimate": s.population_estimate,
            "population_methodology": s.population_methodology,
            "priority_score": s.priority_score,
            "source_data": s.source_data,
            "is_demo": s.is_demo,
        }
        for s in rows
    ]


@router.get("/impact/export")
def export_impact_csv(incident_id: str, db: Session = Depends(get_db)):
    summary = flood_analysis_service.get_detailed_impact_summary(db, incident_id)
    if not summary:
        raise HTTPException(status_code=404, detail="Incident not found.")
    assets = infrastructure_service.list_impact_assets(db, incident_id, limit=2000)

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["incident_id", "is_demo", "asset_id", "asset_type", "name", "exposure_status", "field_damage_status", "operational_status", "source_data"])
    for a in assets:
        writer.writerow([
            incident_id,
            a["is_demo"],
            a["id"],
            a["asset_type"],
            a["name"],
            a["exposure_status"],
            a["field_damage_status"],
            a["operational_status"],
            a["source_data"],
        ])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="relief360_impact_{incident_id}.csv"'},
    )
