from datetime import datetime, timezone
import logging
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import UserRole, get_current_role, require_operator
from app.providers.satellite import discover_sentinel1_products

logger = logging.getLogger("relief360.satellite")

router = APIRouter(prefix="/api/satellite", tags=["satellite-discovery"])


def _validate_date_range(start_date: Optional[str], end_date: Optional[str]) -> None:
    parsed: List[Optional[datetime]] = [None, None]
    for idx, date_str in enumerate((start_date, end_date)):
        if date_str:
            try:
                dt = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
                parsed[idx] = dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
            except ValueError as exc:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid date format: {date_str}. Use ISO 8601 (e.g. 2026-06-01T00:00:00Z).",
                ) from exc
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


class SatelliteProductOut(BaseModel):
    product_id: Optional[str]
    product_name: Optional[str]
    platform: Optional[str]
    product_type: Optional[str]
    sensor_mode: Optional[str]
    polarisation: Optional[str]
    orbit_direction: Optional[str]
    acquisition_start: Optional[str]
    acquisition_end: Optional[str]
    product_size_mb: Optional[float]
    online_availability: Optional[bool]
    footprint_wkt: Optional[str]
    source_url: Optional[str]


class SatelliteDiscoveryResponse(BaseModel):
    status: str
    source: str
    total_matched: int
    products: List[SatelliteProductOut]
    error: Optional[str] = None


@router.post("/discover/sentinel1", response_model=SatelliteDiscoveryResponse)
async def discover_sentinel1(
    request: SatelliteDiscoveryRequest,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    """
    Discover Sentinel-1 GRD products from the Copernicus Data Space Ecosystem (CDSE) OData catalogue.

    Parameters:
    - bbox: Optional bounding box [minx, miny, maxx, maxy] in WGS84 (EPSG:4326)
    - start_date: Optional ISO 8601 start date for acquisition filter
    - end_date: Optional ISO 8601 end date for acquisition filter
    - limit: Maximum results to return (1-50, default 10)

    Returns normalized product metadata including product ID, name, acquisition times,
    sensor mode, polarisation, orbit direction, footprint, size, and online availability.
    """
    require_operator(role)
    _validate_date_range(request.start_date, request.end_date)

    # Validate bbox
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

    # Query CDSE OData catalogue
    try:
        result = await discover_sentinel1_products(
            bbox=request.bbox,
            start_date=request.start_date,
            end_date=request.end_date,
            limit=request.limit,
        )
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
    """
    Discover Sentinel-1 GRD products for a specific incident's bounding box.

    Uses the incident's affected_area_geom as the AOI if available.
    Falls back to a centroid-based buffer if no polygon is defined.

    Requires operator role for catalogue access.
    """
    from app.models.incident import DisasterIncident
    from geoalchemy2.shape import to_shape

    require_operator(role)

    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found.")

    # Derive bbox from incident geometry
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
            # Small buffer around centroid as fallback (approx 0.5 degree)
            bbox = [pt.x - 0.25, pt.y - 0.25, pt.x + 0.25, pt.y + 0.25]
        except Exception as exc:
            logger.warning("Failed to parse centroid_geom for incident %s: %s", incident_id, exc)

    if bbox is None:
        raise HTTPException(
            status_code=400,
            detail="Incident has no geometry to use as AOI for satellite discovery.",
        )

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
