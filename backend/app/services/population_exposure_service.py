from datetime import datetime, timezone
import os
from typing import Any, Dict, Optional
from shapely.geometry.base import BaseGeometry
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.geospatial import PopulationExposure
from app.models.incident import DisasterIncident, new_id


def compute_population_exposure(
    db: Session,
    incident: DisasterIncident,
    flood_union_geom: Optional[BaseGeometry],
) -> PopulationExposure:
    """
    Compute population exposure strictly from a permitted gridded population raster
    (e.g. WorldPop / GPW). NEVER estimates population by multiplying building count.
    When no permitted dataset is configured/readable, records status='unavailable'.
    """
    settings = get_settings()
    provider = settings.population_dataset_provider
    raster_path = settings.population_raster_path
    now = datetime.now(timezone.utc)

    if provider == "none" or not raster_path or not os.path.exists(raster_path):
        reason = (
            "No permitted gridded population dataset configured (POPULATION_DATASET_PROVIDER=none)."
            if provider == "none"
            else f"Configured population raster not found at {raster_path}."
        )
        rec = PopulationExposure(
            id=new_id("pop"),
            incident_id=incident.id,
            status="unavailable",
            total_exposed=None,
            dataset_name=None,
            dataset_license=None,
            methodology=reason,
            uncertainty_notes="RELIEF360 never infers headcount from building footprints.",
            source_data="Unavailable",
            pipeline_version="pop-exp-v0.1",
            processing_timestamp=now,
            is_demo=incident.is_demo,
            data_role="demo" if incident.is_demo else "model_estimate",
        )
        db.add(rec)
        return rec

    if flood_union_geom is None or flood_union_geom.is_empty:
        rec = PopulationExposure(
            id=new_id("pop"),
            incident_id=incident.id,
            status="unavailable",
            total_exposed=None,
            dataset_name=provider,
            methodology="No mapped flood polygons available to intersect population raster.",
            source_data=provider,
            pipeline_version="pop-exp-v0.1",
            processing_timestamp=now,
            is_demo=incident.is_demo,
            data_role="demo" if incident.is_demo else "model_estimate",
        )
        db.add(rec)
        return rec

    try:
        import numpy as np
        import rasterio
        from rasterio.mask import mask as rasterio_mask
        from shapely.geometry import mapping

        with rasterio.open(raster_path) as src:
            out_img, _ = rasterio_mask(src, [mapping(flood_union_geom)], crop=True, nodata=src.nodata)
            arr = out_img[0].astype("float64")
            if src.nodata is not None:
                arr = np.where(arr == src.nodata, 0.0, arr)
            arr = np.where(arr < 0, 0.0, arr)
            total = int(round(float(np.sum(arr))))

        rec = PopulationExposure(
            id=new_id("pop"),
            incident_id=incident.id,
            status="completed",
            total_exposed=total,
            uncertainty_low=int(round(total * 0.85)),
            uncertainty_high=int(round(total * 1.15)),
            dataset_name=provider,
            dataset_license="CC-BY-4.0 (User-provided gridded population raster)",
            methodology=f"Zonal sum over flood polygon mask using {provider} raster.",
            uncertainty_notes="±15% spatial resampling & flood-boundary uncertainty band.",
            source_data=provider,
            pipeline_version="pop-exp-v0.2",
            processing_timestamp=now,
            is_demo=incident.is_demo,
            data_role="demo" if incident.is_demo else "model_estimate",
        )
        db.add(rec)
        return rec
    except Exception as exc:
        rec = PopulationExposure(
            id=new_id("pop"),
            incident_id=incident.id,
            status="unavailable",
            total_exposed=None,
            dataset_name=provider,
            methodology=f"Raster zonal statistics failed: {exc}",
            source_data=provider,
            pipeline_version="pop-exp-v0.2",
            processing_timestamp=now,
            is_demo=incident.is_demo,
            data_role="demo" if incident.is_demo else "model_estimate",
        )
        db.add(rec)
        return rec


def serialize_population_exposure(rec: Optional[PopulationExposure]) -> Dict[str, Any]:
    if not rec:
        return {
            "status": "unavailable",
            "total_exposed": None,
            "uncertainty_low": None,
            "uncertainty_high": None,
            "dataset_name": None,
            "methodology": "Population exposure not yet computed.",
            "uncertainty_notes": None,
        }
    return {
        "status": rec.status,
        "total_exposed": rec.total_exposed,
        "uncertainty_low": rec.uncertainty_low,
        "uncertainty_high": rec.uncertainty_high,
        "dataset_name": rec.dataset_name,
        "dataset_license": rec.dataset_license,
        "methodology": rec.methodology,
        "uncertainty_notes": rec.uncertainty_notes,
        "processing_timestamp": rec.processing_timestamp.isoformat(),
        "is_demo": rec.is_demo,
    }
