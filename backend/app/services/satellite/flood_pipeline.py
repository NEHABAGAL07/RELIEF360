from __future__ import annotations

from datetime import datetime, timezone
import os
from pathlib import Path
from typing import Any, Dict, List, Optional
import numpy as np
from pyproj import Transformer
from shapely.geometry import mapping, shape
from shapely.ops import transform as shapely_transform
from sqlalchemy.orm import Session

from app.models.geospatial import ProcessingJob
from app.models.incident import DisasterIncident, new_id
from app.providers.satellite import get_cdse_availability_status
from app.services.flood_analysis_service import store_flood_geojson_result
from app.services.geometry_utils import compute_geodesic_area_km2
from app.services.realtime_service import ws_hub
from app.services.satellite.sar_detector import (
    FloodDetector,
    SarBackscatterThresholdDetector,
    to_db,
)


def _run_geojson_submission(
    db: Session,
    inc: DisasterIncident,
    incident_id: str,
    geojson_features: Optional[List[Dict[str, Any]]],
    source_data: Optional[str],
    pipeline_version: str,
    confidence: Optional[float],
    acquisition_date: Optional[datetime],
    actor_role: str,
) -> Dict[str, Any]:
    if not geojson_features:
        raise ValueError("geojson_features required when mode='geojson_submission'.")
    fres = store_flood_geojson_result(
        db=db,
        incident_id=incident_id,
        features=geojson_features,
        source_data=source_data or "External Flood Segmentation Model",
        pipeline_version=pipeline_version,
        confidence=confidence,
        methodology="External flood segmentation polygon ingestion with geodesic PostGIS storage.",
        is_demo=inc.is_demo,
        data_role="demo" if inc.is_demo else "model_estimate",
        actor_role=actor_role,
    )
    if acquisition_date:
        fres.acquisition_date = acquisition_date
    fres.processing_method = "geojson_submission"
    fres.provenance = {"mode": "geojson_submission", "pipeline_version": pipeline_version}
    db.commit()
    ws_hub.emit_sync(
        "analysis_completed",
        {"flood_result_id": fres.id, "total_area_km2": fres.total_area_km2, "is_demo": fres.is_demo},
        incident_id=incident_id,
    )
    return {
        "status": "completed",
        "job_id": fres.job_id,
        "flood_result_id": fres.id,
        "total_area_km2": fres.total_area_km2,
        "confidence": fres.confidence,
        "source_data": fres.source_data,
        "is_demo": fres.is_demo,
        "data_role": fres.data_role,
    }


def _handle_cdse_unavailable(
    db: Session,
    inc: DisasterIncident,
    incident_id: str,
    scene_id: Optional[str],
    mode: str,
    pipeline_version: str,
) -> Dict[str, Any]:
    cdse_status = get_cdse_availability_status()
    now = datetime.now(timezone.utc)
    reason = (
        "No local preprocessed SAR GeoTIFF provided and CDSE product download is not authorized."
        if not cdse_status["download_authorized"]
        else "No local preprocessed SAR GeoTIFF provided. Download and preprocess a Sentinel-1 scene first or submit post_raster_path."
    )
    job = ProcessingJob(
        id=new_id("job"),
        incident_id=incident_id,
        job_type="flood_analysis",
        status="unavailable",
        progress_pct=0,
        stage="credentials_or_imagery_unavailable",
        parameters={"scene_id": scene_id, "mode": mode},
        error_message=reason,
        pipeline_version=pipeline_version,
        is_demo=inc.is_demo,
        started_at=now,
        completed_at=now,
    )
    db.add(job)
    db.commit()
    return {
        "status": "unavailable",
        "job_id": job.id,
        "reason": reason,
        "cdse": cdse_status,
    }


def run_flood_analysis_pipeline(
    db: Session,
    incident_id: str,
    mode: str = "auto",
    post_raster_path: Optional[str] = None,
    pre_raster_path: Optional[str] = None,
    permanent_water_mask_path: Optional[str] = None,
    scene_id: Optional[str] = None,
    threshold_db: Optional[float] = None,
    delta_db: float = -2.5,
    min_polygon_area_km2: float = 0.005,
    source_data: Optional[str] = None,
    acquisition_date: Optional[datetime] = None,
    pipeline_version: str = "sar-otsu-v1",
    geojson_features: Optional[List[Dict[str, Any]]] = None,
    confidence: Optional[float] = None,
    detector: Optional[FloodDetector] = None,
    actor_role: str = "operator",
) -> Dict[str, Any]:
    """
    Modular, multi-stage satellite flood analysis pipeline.
    Supports GeoJSON model ingestion, local SAR GeoTIFF preprocessing/segmentation,
    and explicit availability failure when imagery/credentials are absent.
    """
    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        raise ValueError("Incident not found.")

    if mode == "auto":
        if geojson_features:
            mode = "geojson_submission"
        elif post_raster_path:
            mode = "local_sar_geotiff"
        else:
            mode = "cdse_product"

    if mode == "geojson_submission":
        return _run_geojson_submission(
            db, inc, incident_id, geojson_features, source_data, pipeline_version, confidence, acquisition_date, actor_role
        )

    if mode == "cdse_product":
        return _handle_cdse_unavailable(db, inc, incident_id, scene_id, mode, pipeline_version)

    if not post_raster_path or not os.path.exists(post_raster_path):
        raise ValueError(f"Post-event SAR raster not found at: {post_raster_path}")
    if pre_raster_path and not os.path.exists(pre_raster_path):
        raise ValueError(f"Pre-event SAR raster not found at: {pre_raster_path}")

    now = datetime.now(timezone.utc)
    job = ProcessingJob(
        id=new_id("job"),
        incident_id=incident_id,
        job_type="flood_analysis",
        status="running",
        progress_pct=15,
        stage="validate_and_load_sar",
        parameters={"post_raster_path": post_raster_path, "pre_raster_path": pre_raster_path},
        pipeline_version=pipeline_version,
        is_demo=inc.is_demo,
        started_at=now,
    )
    db.add(job)
    db.flush()

    try:
        import rasterio
        from rasterio.features import shapes as rasterio_shapes
        from rasterio.warp import Resampling, reproject

        with rasterio.open(post_raster_path) as post_src:
            post_raw = post_src.read(1).astype(np.float64)
            post_db, valid_mask = to_db(post_raw, post_src.nodata)
            transform_affine = post_src.transform
            src_crs = post_src.crs
            height, width = post_raw.shape

            pre_db: Optional[np.ndarray] = None
            if pre_raster_path:
                with rasterio.open(pre_raster_path) as pre_src:
                    pre_aligned = np.empty((height, width), dtype=np.float64)
                    reproject(
                        source=rasterio.band(pre_src, 1),
                        destination=pre_aligned,
                        src_transform=pre_src.transform,
                        src_crs=pre_src.crs,
                        dst_transform=transform_affine,
                        dst_crs=src_crs,
                        resampling=Resampling.bilinear,
                    )
                    pre_db, pre_valid = to_db(pre_aligned, pre_src.nodata)
                    valid_mask = valid_mask & pre_valid

            perm_water_mask: Optional[np.ndarray] = None
            if permanent_water_mask_path and os.path.exists(permanent_water_mask_path):
                with rasterio.open(permanent_water_mask_path) as wm_src:
                    wm_arr = np.empty((height, width), dtype=np.float64)
                    reproject(
                        source=rasterio.band(wm_src, 1),
                        destination=wm_arr,
                        src_transform=wm_src.transform,
                        src_crs=wm_src.crs,
                        dst_transform=transform_affine,
                        dst_crs=src_crs,
                        resampling=Resampling.nearest,
                    )
                    perm_water_mask = wm_arr > 0

        job.progress_pct = 55
        job.stage = "sar_segmentation"
        db.flush()

        active_detector = detector or SarBackscatterThresholdDetector()
        seg = active_detector.segment(
            post_db=post_db,
            pre_db=pre_db,
            valid_mask=valid_mask,
            threshold_db=threshold_db,
            delta_db=delta_db,
        )
        flood_mask = seg["mask"]
        if perm_water_mask is not None:
            flood_mask = flood_mask & (~perm_water_mask)

        job.progress_pct = 75
        job.stage = "vectorize_postgis"
        db.flush()

        transformer = None
        if src_crs and str(src_crs).upper() != "EPSG:4326":
            transformer = Transformer.from_crs(src_crs, "EPSG:4326", always_xy=True)

        features: List[Dict[str, Any]] = []
        for geom_dict, val in rasterio_shapes(
            flood_mask.astype(np.uint8), mask=flood_mask, transform=transform_affine
        ):
            if int(val) != 1:
                continue
            shp = shape(geom_dict)
            if transformer is not None:
                shp = shapely_transform(transformer.transform, shp)
            if shp.is_empty:
                continue
            if not shp.is_valid:
                shp = shp.buffer(0)
            area_km2 = compute_geodesic_area_km2(shp)
            if area_km2 < min_polygon_area_km2:
                continue
            features.append(
                {
                    "type": "Feature",
                    "geometry": mapping(shp),
                    "properties": {
                        "severity_class": "high" if area_km2 >= 1.0 else "moderate",
                        "confidence": seg["confidence"],
                    },
                }
            )

        if not features:
            job.status = "completed"
            job.progress_pct = 100
            job.stage = "completed_no_flood_detected"
            job.completed_at = datetime.now(timezone.utc)
            job.result_summary = {
                "polygons": 0,
                "total_area_km2": 0.0,
                "threshold_db": seg["threshold_db"],
            }
            db.commit()
            return {
                "status": "completed",
                "job_id": job.id,
                "flood_result_id": None,
                "total_area_km2": 0.0,
                "polygons_count": 0,
                "threshold_db": seg["threshold_db"],
                "methodology": seg["method_desc"],
                "is_demo": inc.is_demo,
            }

        fres = store_flood_geojson_result(
            db=db,
            incident_id=incident_id,
            features=features,
            source_data=source_data or f"Sentinel-1 SAR ({Path(post_raster_path).name})",
            pipeline_version=active_detector.version,
            confidence=seg["confidence"],
            methodology=seg["method_desc"],
            limitations="SAR backscatter thresholding can confuse flat dry surfaces (sand/roads) or emergent vegetation; verify with field reports.",
            is_demo=inc.is_demo,
            data_role="demo" if inc.is_demo else "model_estimate",
            actor_role=actor_role,
        )
        fres.acquisition_date = acquisition_date
        fres.processing_method = active_detector.name
        fres.uncertainty_notes = (
            f"Threshold={seg['threshold_db']} dB; permanent_water_masked={perm_water_mask is not None}"
        )
        fres.provenance = {
            "mode": "local_sar_geotiff",
            "post_raster": Path(post_raster_path).name,
            "pre_raster": Path(pre_raster_path).name if pre_raster_path else None,
            "detector": active_detector.name,
            "threshold_db": seg["threshold_db"],
        }

        job.status = "completed"
        job.progress_pct = 100
        job.stage = "completed"
        job.completed_at = datetime.now(timezone.utc)
        job.result_summary = {
            "flood_result_id": fres.id,
            "polygons": len(features),
            "total_area_km2": fres.total_area_km2,
            "threshold_db": seg["threshold_db"],
        }
        db.commit()
        ws_hub.emit_sync(
            "analysis_completed",
            {"flood_result_id": fres.id, "total_area_km2": fres.total_area_km2, "is_demo": fres.is_demo},
            incident_id=incident_id,
        )
        return {
            "status": "completed",
            "job_id": job.id,
            "flood_result_id": fres.id,
            "total_area_km2": fres.total_area_km2,
            "polygons_count": len(features),
            "confidence": fres.confidence,
            "threshold_db": seg["threshold_db"],
            "methodology": seg["method_desc"],
            "source_data": fres.source_data,
            "is_demo": fres.is_demo,
            "data_role": fres.data_role,
        }
    except Exception as exc:
        job.status = "failed"
        job.stage = "failed"
        job.error_message = str(exc)
        job.completed_at = datetime.now(timezone.utc)
        db.commit()
        raise
