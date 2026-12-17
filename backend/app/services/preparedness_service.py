import os
from typing import Any, Dict, List, Optional
from geoalchemy2.shape import from_shape, to_shape
import numpy as np
from shapely.geometry import MultiPolygon, Polygon, box
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.geospatial import VulnerabilityAssessment
from app.models.incident import DisasterIncident, new_id
from app.services.geometry_utils import geom_to_geojson
from app.services.incident_service import record_audit


def list_vulnerability_assessments(
    db: Session,
    incident_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    stmt = select(VulnerabilityAssessment).order_by(desc(VulnerabilityAssessment.created_at))
    if incident_id:
        stmt = stmt.where(VulnerabilityAssessment.incident_id == incident_id)
    rows = db.execute(stmt).scalars().all()
    return [
        {
            "id": r.id,
            "region_name": r.region_name,
            "incident_id": r.incident_id,
            "susceptibility_level": r.susceptibility_level,
            "mean_elevation_m": r.mean_elevation_m,
            "mean_slope_deg": r.mean_slope_deg,
            "drainage_proximity_m": r.drainage_proximity_m,
            "methodology": r.methodology,
            "limitations": r.limitations,
            "source_data": r.source_data,
            "is_demo": r.is_demo,
            "data_role": r.data_role,
            "geometry": geom_to_geojson(r.geom),
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


def compute_dem_vulnerability(
    db: Session,
    incident_id: str,
    actor_role: str = "operator",
) -> Dict[str, Any]:
    """
    Compute pre-disaster terrain susceptibility from a real DEM GeoTIFF (`DEM_RASTER_PATH`).
    Never fabricates DEM elevation or slope when raster is missing.
    """
    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        raise ValueError("Incident not found.")

    settings = get_settings()
    dem_path = settings.dem_raster_path
    if not dem_path or not os.path.exists(dem_path):
        return {
            "status": "unavailable",
            "reason": "No local DEM raster configured (DEM_RASTER_PATH unset or file missing).",
            "dem_provider": settings.dem_provider,
            "assessment": None,
        }

    import rasterio
    from rasterio.mask import mask as rasterio_mask
    from shapely.geometry import mapping

    aoi_geom = None
    if inc.affected_area_geom:
        aoi_geom = to_shape(inc.affected_area_geom)
    elif inc.centroid_geom:
        pt = to_shape(inc.centroid_geom)
        aoi_geom = box(pt.x - 0.08, pt.y - 0.08, pt.x + 0.08, pt.y + 0.08)
    else:
        raise ValueError("Incident has no geometry for terrain susceptibility computation.")

    with rasterio.open(dem_path) as src:
        out_img, _ = rasterio_mask(src, [mapping(aoi_geom)], crop=True, nodata=src.nodata)
        dem = out_img[0].astype(np.float64)
        valid = np.isfinite(dem)
        if src.nodata is not None:
            valid = valid & (dem != src.nodata)
        if not np.any(valid):
            return {
                "status": "unavailable",
                "reason": "DEM raster has no valid pixels covering the incident AOI.",
                "assessment": None,
            }
        dem_clean = np.where(valid, dem, np.nanmean(dem[valid]))
        res_x = abs(float(src.res[0])) * (111_320.0 if (src.crs and src.crs.is_geographic) else 1.0)
        res_y = abs(float(src.res[1])) * (111_320.0 if (src.crs and src.crs.is_geographic) else 1.0)
        gy, gx = np.gradient(dem_clean, max(res_y, 1.0), max(res_x, 1.0))
        slope_deg = np.degrees(np.arctan(np.hypot(gx, gy)))
        mean_elev = round(float(np.mean(dem_clean[valid])), 2)
        mean_slope = round(float(np.mean(slope_deg[valid])), 2)

    level = "high" if mean_slope < 2.0 else ("moderate" if mean_slope < 6.0 else "low")
    poly = aoi_geom if isinstance(aoi_geom, MultiPolygon) else MultiPolygon([aoi_geom]) if isinstance(aoi_geom, Polygon) else MultiPolygon([aoi_geom.convex_hull])

    va = VulnerabilityAssessment(
        id=new_id("vuln"),
        region_name=f"{inc.district or inc.state or inc.name} Terrain Susceptibility",
        incident_id=incident_id,
        geom=from_shape(poly, srid=4326),
        susceptibility_level=level,
        mean_elevation_m=mean_elev,
        mean_slope_deg=mean_slope,
        drainage_proximity_m=None,
        methodology=f"DEM elevation & slope gradient analysis ({settings.dem_provider}).",
        limitations="Terrain susceptibility indicates topographic flood-proneness only; not a hydrologic forecast.",
        source_data=settings.dem_provider,
        is_demo=inc.is_demo,
        data_role="demo" if inc.is_demo else "model_estimate",
    )
    db.add(va)
    record_audit(
        db,
        action="vulnerability_computed",
        entity_type="VulnerabilityAssessment",
        entity_id=va.id,
        incident_id=incident_id,
        actor_role=actor_role,
        details={"level": level, "mean_elevation_m": mean_elev, "mean_slope_deg": mean_slope},
    )
    db.commit()
    db.refresh(va)
    return {
        "status": "completed",
        "assessment": list_vulnerability_assessments(db, incident_id=incident_id)[0],
    }
