from datetime import datetime, timezone
import logging
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import UserRole, get_current_role, require_operator
from app.providers.satellite import (
    discover_sentinel1_products,
    get_cdse_availability_status,
    get_sentinel1_product_metadata,
)
from app.schemas.satellite import (
    FloodAnalyzeRequest,
    SatelliteDiscoveryRequest,
    SatelliteDiscoveryResponse,
    SatelliteSceneOut,
    ScenePersistRequest,
    ValidationRunCreate,
)
from app.services import satellite_pipeline_service

<<<<<<< HEAD
logger = logging.getLogger("relief360.satellite")

router = APIRouter(prefix="/api/satellite", tags=["satellite-discovery"])


def _validate_date_range(start_date: Optional[str], end_date: Optional[str]) -> None:
    parsed: List[Optional[datetime]] = [None, None]
    for idx, date_str in enumerate((start_date, end_date)):
        if date_str:
            try:
                dt = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
                parsed[idx] = dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
=======
router = APIRouter(prefix="/api/satellite", tags=["satellite-intelligence"])


def _validate_iso_dates(*dates: Optional[str]) -> None:
    for date_str in dates:
        if date_str:
            try:
                datetime.fromisoformat(date_str.replace("Z", "+00:00"))
>>>>>>> 86141b654dd012b17c616003a3b45046332198ff
            except ValueError as exc:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid date format: {date_str}. Use ISO 8601 (e.g. 2026-06-01T00:00:00Z).",
                ) from exc
<<<<<<< HEAD
    if parsed[0] is not None and parsed[1] is not None and parsed[0] > parsed[1]:
        raise HTTPException(
            status_code=400,
            detail="start_date must be earlier than or equal to end_date.",
        )


class SatelliteDiscoveryRequest(BaseModel):
    bbox: Optional[List[float]] = Field(default=None, description="Bounding box as [minx, miny, maxx, maxy]")
    start_date: Optional[str] = Field(default=None, description="ISO 8601 start date (e.g. 2026-06-01T00:00:00Z)")
    end_date: Optional[str] = Field(default=None, description="ISO 8601 end date (e.g. 2026-06-15T23:59:59Z)")
    limit: int = Field(default=10, ge=1, le=50, description="Maximum number of results")
=======
>>>>>>> 86141b654dd012b17c616003a3b45046332198ff


@router.get("/status")
def satellite_provider_status():
    """Return CDSE discovery/download credential availability without exposing secrets."""
    return get_cdse_availability_status()


@router.post("/discover/sentinel1", response_model=SatelliteDiscoveryResponse)
async def discover_sentinel1(
    request: SatelliteDiscoveryRequest,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    """
    Discover Sentinel-1 GRD products from the Copernicus Data Space Ecosystem (CDSE) OData catalogue.
    Strictly performs product discovery (not flood detection).
    """
    require_operator(role)
<<<<<<< HEAD
    _validate_date_range(request.start_date, request.end_date)

    # Validate bbox
=======
    _validate_iso_dates(request.start_date, request.end_date)

>>>>>>> 86141b654dd012b17c616003a3b45046332198ff
    if request.bbox is not None:
        if len(request.bbox) != 4:
            raise HTTPException(
                status_code=400,
                detail="bbox must be an array of 4 numbers: [minx, miny, maxx, maxy]",
            )
        minx, miny, maxx, maxy = request.bbox
        if not (-180 <= minx <= maxx <= 180 and -90 <= miny <= maxy <= 90):
            raise HTTPException(
                status_code=400,
                detail="Invalid bbox coordinates. Must be valid WGS84 bounds.",
            )

    try:
        kwargs = {
            "bbox": request.bbox,
            "start_date": request.start_date,
            "end_date": request.end_date,
            "limit": request.limit,
        }
        if request.orbit_direction:
            kwargs["orbit_direction"] = request.orbit_direction
        if request.polarisation:
            kwargs["polarisation"] = request.polarisation
        if request.sensor_mode:
            kwargs["sensor_mode"] = request.sensor_mode
        result = await discover_sentinel1_products(**kwargs)
    except Exception as exc:
        result = {
            "status": "error",
            "source": "Copernicus Data Space Ecosystem (CDSE) OData",
            "total_matched": 0,
            "error": f"Discovery failed: {exc}",
            "products": [],
        }

    return result


@router.get("/discover/sentinel1/incident/{incident_id}", response_model=SatelliteDiscoveryResponse)
async def discover_sentinel1_for_incident(
    incident_id: str,
    start_date: Optional[str] = Query(default=None, description="ISO 8601 start date"),
    end_date: Optional[str] = Query(default=None, description="ISO 8601 end date"),
    limit: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    """Discover Sentinel-1 GRD products for an incident's geometry."""
    from app.models.incident import DisasterIncident
    from geoalchemy2.shape import to_shape

    require_operator(role)

    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found.")

    bbox = None
    if inc.affected_area_geom:
        try:
            geom = to_shape(inc.affected_area_geom)
            minx, miny, maxx, maxy = geom.bounds
            bbox = [minx, miny, maxx, maxy]
        except Exception as exc:
            logger.warning("Failed to parse affected_area_geom for incident %s: %s", incident_id, exc)

    if bbox is None and inc.centroid_geom:
        try:
            pt = to_shape(inc.centroid_geom)
            bbox = [pt.x - 0.25, pt.y - 0.25, pt.x + 0.25, pt.y + 0.25]
        except Exception as exc:
            logger.warning("Failed to parse centroid_geom for incident %s: %s", incident_id, exc)

    if bbox is None:
        raise HTTPException(
            status_code=400,
            detail="Incident has no geometry to use as AOI for satellite discovery.",
        )

<<<<<<< HEAD
    _validate_date_range(start_date, end_date)

    try:
        return await discover_sentinel1_products(
            bbox=bbox,
            start_date=start_date,
            end_date=end_date,
            limit=limit,
        )
    except Exception as exc:
        logger.warning("Incident satellite discovery failed for %s: %s", incident_id, exc)
        return {
            "status": "error",
            "source": "Copernicus Data Space Ecosystem (CDSE) OData",
            "total_matched": 0,
            "error": f"Discovery failed: {exc}",
            "products": [],
        }
=======
    _validate_iso_dates(start_date, end_date)
    return await discover_sentinel1_products(
        bbox=bbox,
        start_date=start_date,
        end_date=end_date,
        limit=limit,
    )


@router.get("/products/{product_id}")
async def get_product_metadata(
    product_id: str,
    role: UserRole = Depends(get_current_role),
):
    require_operator(role)
    res = await get_sentinel1_product_metadata(product_id)
    if res.get("status") == "not_found":
        raise HTTPException(status_code=404, detail=res.get("error"))
    return res


@router.get("/incidents/{incident_id}/scenes", response_model=List[SatelliteSceneOut])
def get_incident_scene_history(incident_id: str, db: Session = Depends(get_db)):
    return satellite_pipeline_service.list_incident_scenes(db, incident_id)


@router.post("/incidents/{incident_id}/scenes/discover")
async def discover_and_persist_incident_scenes(
    incident_id: str,
    payload: ScenePersistRequest,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator(role)
    _validate_iso_dates(payload.start_date, payload.end_date)
    try:
        res = await satellite_pipeline_service.discover_and_save_scenes(
            db=db,
            incident_id=incident_id,
            start_date=payload.start_date,
            end_date=payload.end_date,
            role=payload.role,
            limit=payload.limit,
            orbit_direction=payload.orbit_direction,
            actor_role=role.value,
        )
    except ValueError as exc:
        msg = str(exc)
        raise HTTPException(status_code=404 if "not found" in msg.lower() else 400, detail=msg) from exc

    return {
        "status": res["status"],
        "source": res.get("source"),
        "total_matched": res.get("total_matched", 0),
        "saved_count": res.get("saved_count", 0),
        "error": res.get("error"),
        "scenes": [SatelliteSceneOut.model_validate(s) for s in res.get("scenes", [])],
    }


@router.post("/incidents/{incident_id}/scenes/{scene_id}/download")
async def download_incident_scene(
    incident_id: str,
    scene_id: str,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator(role)
    try:
        return await satellite_pipeline_service.download_incident_scene(
            db=db, incident_id=incident_id, scene_id=scene_id, actor_role=role.value
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/incidents/{incident_id}/analyze")
def run_incident_flood_analysis(
    incident_id: str,
    payload: FloodAnalyzeRequest,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    """
    Execute the modular SAR flood analysis pipeline (local GeoTIFF processing,
    external ML GeoJSON ingestion, or explicit availability check if CDSE credentials/rasters are absent).
    """
    require_operator(role)
    try:
        return satellite_pipeline_service.run_flood_analysis_pipeline(
            db=db,
            incident_id=incident_id,
            mode=payload.mode,
            post_raster_path=payload.post_raster_path,
            pre_raster_path=payload.pre_raster_path,
            permanent_water_mask_path=payload.permanent_water_mask_path,
            scene_id=payload.scene_id,
            threshold_db=payload.threshold_db,
            delta_db=payload.delta_db,
            min_polygon_area_km2=payload.min_polygon_area_km2,
            source_data=payload.source_data,
            acquisition_date=payload.acquisition_date,
            pipeline_version=payload.pipeline_version,
            geojson_features=payload.geojson_features,
            confidence=payload.confidence,
            actor_role=role.value,
        )
    except ValueError as exc:
        msg = str(exc)
        raise HTTPException(status_code=404 if "incident not found" in msg.lower() else 400, detail=msg) from exc


@router.get("/incidents/{incident_id}/validation")
def list_incident_validations(incident_id: str, db: Session = Depends(get_db)):
    rows = satellite_pipeline_service.list_validation_runs(db, incident_id)
    return [
        {
            "id": r.id,
            "incident_id": r.incident_id,
            "flood_result_id": r.flood_result_id,
            "reference_product_name": r.reference_product_name,
            "reference_source_url": r.reference_source_url,
            "data_role": r.data_role,
            "iou": r.iou,
            "f1_score": r.f1_score,
            "precision": r.precision,
            "recall": r.recall,
            "status": r.status,
            "notes": r.notes,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/incidents/{incident_id}/validation")
def create_incident_validation(
    incident_id: str,
    payload: ValidationRunCreate,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator(role)
    try:
        r = satellite_pipeline_service.run_validation_comparison(
            db=db,
            incident_id=incident_id,
            reference_product_name=payload.reference_product_name,
            reference_geojson=payload.reference_geojson,
            flood_result_id=payload.flood_result_id,
            reference_source_url=payload.reference_source_url,
            notes=payload.notes,
            actor_role=role.value,
        )
        return {
            "id": r.id,
            "incident_id": r.incident_id,
            "flood_result_id": r.flood_result_id,
            "reference_product_name": r.reference_product_name,
            "data_role": r.data_role,
            "iou": r.iou,
            "f1_score": r.f1_score,
            "precision": r.precision,
            "recall": r.recall,
            "status": r.status,
            "notes": r.notes,
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
>>>>>>> 86141b654dd012b17c616003a3b45046332198ff
