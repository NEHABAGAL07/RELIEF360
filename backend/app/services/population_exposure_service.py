from datetime import datetime, timezone
import os
from pathlib import Path
from typing import Any, Dict, Optional
from pyproj import Transformer
from shapely.geometry import mapping
from shapely.geometry.base import BaseGeometry
from shapely.ops import transform as shapely_transform
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.geospatial import PopulationExposure
from app.models.incident import DisasterIncident, new_id

DATASET_METADATA = {
    "worldpop_local": {
        "display_name": "WorldPop Gridded Population Count",
        "license": "CC-BY-4.0 (WorldPop)",
    },
    "gpw_local": {
        "display_name": "NASA SEDAC Gridded Population of the World (GPWv4)",
        "license": "CC-BY-4.0 (CIESIN / SEDAC)",
    },
}


def compute_population_exposure(
    db: Session,
    incident: DisasterIncident,
    flood_union_geom: Optional[BaseGeometry],
) -> PopulationExposure:
    """
    Compute population exposure strictly from a permitted gridded population raster
    (e.g. WorldPop / GPW). NEVER estimates population by multiplying building count.
    Reprojects flood geometry to match raster CRS when necessary.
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
            spatial_resolution_m=None,
            dataset_date=None,
            methodology=reason,
            uncertainty_notes="RELIEF360 never infers headcount from building footprints.",
            source_data="Unavailable",
            pipeline_version="pop-exp-v0.3",
            processing_timestamp=now,
            is_demo=incident.is_demo,
            data_role="demo" if incident.is_demo else "model_estimate",
        )
        db.add(rec)
        return rec

    if flood_union_geom is None or flood_union_geom.is_empty:
        meta = DATASET_METADATA.get(provider, {"display_name": provider, "license": "Permitted gridded raster"})
        rec = PopulationExposure(
            id=new_id("pop"),
            incident_id=incident.id,
            status="unavailable",
            total_exposed=None,
            dataset_name=meta["display_name"],
            dataset_license=meta["license"],
            methodology="No mapped flood polygons available to intersect population raster.",
            source_data=meta["display_name"],
            pipeline_version="pop-exp-v0.3",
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

        meta = DATASET_METADATA.get(provider, {"display_name": provider, "license": "Permitted gridded raster"})
        with rasterio.open(raster_path) as src:
            geom_for_mask = flood_union_geom
            if src.crs and str(src.crs).upper() != "EPSG:4326":
                transformer = Transformer.from_crs("EPSG:4326", src.crs, always_xy=True)
                geom_for_mask = shapely_transform(transformer.transform, flood_union_geom)

            res_x = abs(float(src.res[0])) if src.res else None
            if res_x is not None and src.crs and src.crs.is_geographic:
                spatial_res_m = round(res_x * 111_320.0, 1)
            else:
                spatial_res_m = round(res_x, 1) if res_x is not None else None

            tags = src.tags() or {}
            dataset_date = tags.get("TIFFTAG_DATETIME") or tags.get("date") or Path(raster_path).stem

            out_img, _ = rasterio_mask(
                src, [mapping(geom_for_mask)], crop=True, nodata=src.nodata, all_touched=False
            )
            arr = out_img[0].astype("float64")
            valid = np.isfinite(arr)
            if src.nodata is not None:
                valid = valid & (arr != src.nodata)
            arr = np.where(valid & (arr > 0), arr, 0.0)
            total = int(round(float(np.sum(arr))))

        rec = PopulationExposure(
            id=new_id("pop"),
            incident_id=incident.id,
            status="completed",
            total_exposed=total,
            uncertainty_low=int(round(total * 0.85)),
            uncertainty_high=int(round(total * 1.15)),
            dataset_name=meta["display_name"],
            dataset_license=meta["license"],
            spatial_resolution_m=spatial_res_m,
            dataset_date=str(dataset_date),
            methodology=(
                f"Zonal sum over flood extent mask using {meta['display_name']} "
                f"(resolution ~{spatial_res_m or 'unknown'} m, CRS-aligned)."
            ),
            uncertainty_notes="±15% spatial resampling, census disaggregation, and flood-boundary uncertainty band.",
            source_data=meta["display_name"],
            pipeline_version="pop-exp-v0.3",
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
            pipeline_version="pop-exp-v0.3",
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
            "spatial_resolution_m": None,
            "dataset_date": None,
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
        "spatial_resolution_m": rec.spatial_resolution_m,
        "dataset_date": rec.dataset_date,
        "methodology": rec.methodology,
        "uncertainty_notes": rec.uncertainty_notes,
        "processing_timestamp": rec.processing_timestamp.isoformat(),
        "is_demo": rec.is_demo,
    }
