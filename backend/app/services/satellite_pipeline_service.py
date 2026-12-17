from __future__ import annotations

from datetime import datetime, timezone
import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Protocol
from geoalchemy2.shape import from_shape, to_shape
import numpy as np
from pyproj import Transformer
from shapely import wkt as shapely_wkt
from shapely.geometry import MultiPolygon, Polygon, mapping, shape
from shapely.ops import transform as shapely_transform, unary_union
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.geospatial import (
    FloodPolygon,
    FloodResult,
    ProcessingJob,
    SatelliteScene,
    ValidationRun,
)
from app.models.incident import DisasterIncident, new_id
from app.providers.satellite import (
    discover_sentinel1_products,
    download_sentinel1_product,
    get_cdse_availability_status,
)
from app.services.flood_analysis_service import (
    compute_exposure_intersections,
    store_flood_geojson_result,
)
from app.services.geometry_utils import (
    compute_geodesic_area_km2,
    geom_to_bbox,
    geom_to_centroid_lonlat,
    validate_polygon_geojson,
)
from app.services.incident_service import record_audit
from app.services.realtime_service import ws_hub

logger = logging.getLogger("relief360.satellite_pipeline")


class FloodDetector(Protocol):
    """Replaceable interface for SAR/ML flood water segmentation detectors."""

    name: str
    version: str

    def segment(
        self,
        post_db: np.ndarray,
        pre_db: Optional[np.ndarray],
        valid_mask: np.ndarray,
        threshold_db: Optional[float],
        delta_db: float,
    ) -> Dict[str, Any]:
        ...


def _otsu_threshold(values: np.ndarray) -> float:
    """Compute Otsu bimodal threshold on finite dB backscatter values."""
    if values.size < 16:
        return -16.0
    vmin, vmax = float(np.percentile(values, 1)), float(np.percentile(values, 99))
    if vmax <= vmin:
        return -16.0
    hist, bin_edges = np.histogram(values, bins=128, range=(vmin, vmax))
    hist = hist.astype(np.float64)
    centers = (bin_edges[:-1] + bin_edges[1:]) / 2.0
    weight1 = np.cumsum(hist)
    weight2 = np.cumsum(hist[::-1])[::-1]
    mean1 = np.cumsum(hist * centers) / np.maximum(weight1, 1e-9)
    mean2 = (np.cumsum((hist * centers)[::-1]) / np.maximum(weight2[::-1], 1e-9))[::-1]
    between_var = weight1[:-1] * weight2[1:] * (mean1[:-1] - mean2[1:]) ** 2
    if between_var.size == 0:
        return -16.0
    idx = int(np.argmax(between_var))
    return float(centers[idx])


def _lee_box_smooth(arr: np.ndarray, valid_mask: np.ndarray) -> np.ndarray:
    """3x3 local-mean speckle reduction preserving invalid pixels."""
    padded = np.pad(np.where(valid_mask, arr, 0.0), 1, mode="edge")
    mask_pad = np.pad(valid_mask.astype(np.float64), 1, mode="edge")
    acc = np.zeros_like(arr, dtype=np.float64)
    cnt = np.zeros_like(arr, dtype=np.float64)
    for dy in (0, 1, 2):
        for dx in (0, 1, 2):
            acc += padded[dy : dy + arr.shape[0], dx : dx + arr.shape[1]]
            cnt += mask_pad[dy : dy + arr.shape[0], dx : dx + arr.shape[1]]
    return np.where(cnt > 0, acc / np.maximum(cnt, 1.0), arr)


class SarBackscatterThresholdDetector:
    """
    Baseline physics-grounded Sentinel-1 SAR flood detector:
    - Converts linear backscatter to dB if needed
    - Applies 3x3 speckle smoothing
    - Uses adaptive Otsu or explicit dB threshold + optional pre-event change delta
    Replaceable by ML segmentation models implementing `FloodDetector`.
    """

    name = "SAR Backscatter Adaptive Threshold + Change Detector"
    version = "sar-otsu-v1"

    def segment(
        self,
        post_db: np.ndarray,
        pre_db: Optional[np.ndarray],
        valid_mask: np.ndarray,
        threshold_db: Optional[float],
        delta_db: float,
    ) -> Dict[str, Any]:
        smooth_post = _lee_box_smooth(post_db, valid_mask)
        finite_vals = smooth_post[valid_mask & np.isfinite(smooth_post)]
        if finite_vals.size == 0:
            raise ValueError("SAR raster contains no finite valid pixels.")

        used_threshold = (
            float(threshold_db)
            if threshold_db is not None
            else min(-12.0, max(-24.0, _otsu_threshold(finite_vals)))
        )
        water_mask = valid_mask & (smooth_post <= used_threshold)

        method_desc = f"Single-date SAR adaptive dB threshold ({used_threshold:.2f} dB)"
        if pre_db is not None:
            smooth_pre = _lee_box_smooth(pre_db, valid_mask)
            change = smooth_post - smooth_pre
            # Flooded: low post backscatter AND significant drop relative to pre-event
            water_mask = water_mask & (change <= delta_db)
            method_desc = (
                f"Pre/Post SAR backscatter change (post <= {used_threshold:.2f} dB and delta <= {delta_db:.2f} dB)"
            )

        # Heuristic confidence from class separability (signal margin around threshold)
        if np.any(water_mask) and np.any(valid_mask & ~water_mask):
            water_mean = float(np.mean(smooth_post[water_mask]))
            dry_mean = float(np.mean(smooth_post[valid_mask & ~water_mask]))
            separation = max(0.0, dry_mean - water_mean)
            confidence = round(min(0.95, max(0.45, separation / 12.0)), 3)
        else:
            confidence = 0.5

        return {
            "mask": water_mask,
            "threshold_db": round(used_threshold, 3),
            "confidence": confidence,
            "method_desc": method_desc,
        }


def _to_db(arr: np.ndarray, nodata: Optional[float]) -> tuple[np.ndarray, np.ndarray]:
    valid = np.isfinite(arr)
    if nodata is not None:
        valid = valid & (arr != nodata)
    # If values are predominantly non-negative, treat as linear amplitude/intensity -> dB
    finite = arr[valid]
    if finite.size > 0 and float(np.percentile(finite, 5)) >= 0.0:
        valid = valid & (arr > 0)
        db = np.where(valid, 10.0 * np.log10(np.maximum(arr, 1e-10)), np.nan)
        return db.astype(np.float64), valid
    return arr.astype(np.float64), valid


def _parse_iso_dt(val: Optional[str]) -> Optional[datetime]:
    if not val:
        return None
    try:
        return datetime.fromisoformat(val.replace("Z", "+00:00"))
    except ValueError:
        return None


def _incident_bbox(inc: DisasterIncident) -> Optional[List[float]]:
    bbox = geom_to_bbox(inc.affected_area_geom)
    if bbox:
        return bbox
    centroid = geom_to_centroid_lonlat(inc.centroid_geom)
    if centroid:
        lon, lat = centroid
        return [lon - 0.25, lat - 0.25, lon + 0.25, lat + 0.25]
    return None


async def discover_and_save_scenes(
    db: Session,
    incident_id: str,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    role: str = "post_event",
    limit: int = 10,
    orbit_direction: Optional[str] = None,
    actor_role: str = "operator",
) -> Dict[str, Any]:
    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        raise ValueError("Incident not found.")

    bbox = _incident_bbox(inc)
    if not bbox:
        raise ValueError("Incident has no geometry to use as AOI for satellite discovery.")

    result = await discover_sentinel1_products(
        bbox=bbox,
        start_date=start_date,
        end_date=end_date,
        limit=limit,
        orbit_direction=orbit_direction,
    )
    if result.get("status") != "ok":
        return {
            "status": result.get("status", "error"),
            "source": result.get("source"),
            "saved_count": 0,
            "total_matched": 0,
            "error": result.get("error"),
            "scenes": [],
        }

    existing_ids = {
        r[0]
        for r in db.execute(
            select(SatelliteScene.scene_id).where(SatelliteScene.incident_id == incident_id)
        ).all()
    }

    saved_scenes: List[SatelliteScene] = []
    for prod in result.get("products", []):
        scene_id = prod.get("product_id") or prod.get("product_name")
        if not scene_id or scene_id in existing_ids:
            continue
        bbox_wkb = None
        if prod.get("footprint_wkt"):
            try:
                wkt_str = prod["footprint_wkt"].split(";")[-1]
                shp = shapely_wkt.loads(wkt_str)
                if isinstance(shp, MultiPolygon) and len(shp.geoms) > 0:
                    shp = shp.geoms[0]
                if isinstance(shp, Polygon):
                    bbox_wkb = from_shape(shp, srid=4326)
            except Exception:
                bbox_wkb = None

        scn = SatelliteScene(
            id=new_id("scn"),
            incident_id=incident_id,
            provider="cdse",
            scene_id=scene_id,
            sensor=prod.get("platform") or "Sentinel-1",
            role=role,
            acquisition_time=_parse_iso_dt(prod.get("acquisition_start")),
            relative_orbit=prod.get("relative_orbit"),
            polarization=prod.get("polarisation"),
            product_type=prod.get("product_type"),
            sensor_mode=prod.get("sensor_mode"),
            orbit_direction=prod.get("orbit_direction"),
            online_availability=prod.get("online_availability"),
            download_status="discovered",
            product_size_mb=prod.get("product_size_mb"),
            bbox_geom=bbox_wkb,
            asset_url=prod.get("source_url"),
            metadata_json=prod,
            is_demo=inc.is_demo,
            data_role="satellite_observed",
        )
        db.add(scn)
        saved_scenes.append(scn)
        existing_ids.add(scene_id)

    if saved_scenes:
        avail = dict(inc.data_availability or {})
        avail["imagery"] = "available"
        inc.data_availability = avail
        record_audit(
            db,
            action="satellite_scenes_discovered",
            entity_type="SatelliteScene",
            incident_id=incident_id,
            actor_role=actor_role,
            details={"saved_count": len(saved_scenes), "role": role},
        )
        db.commit()
        for scn in saved_scenes:
            db.refresh(scn)

    return {
        "status": "ok",
        "source": result.get("source"),
        "total_matched": result.get("total_matched", 0),
        "saved_count": len(saved_scenes),
        "scenes": saved_scenes,
    }


def list_incident_scenes(db: Session, incident_id: str) -> List[SatelliteScene]:
    return (
        db.execute(
            select(SatelliteScene)
            .where(SatelliteScene.incident_id == incident_id)
            .order_by(desc(SatelliteScene.acquisition_time), desc(SatelliteScene.created_at))
        )
        .scalars()
        .all()
    )


async def download_incident_scene(
    db: Session,
    incident_id: str,
    scene_id: str,
    actor_role: str = "operator",
) -> Dict[str, Any]:
    scn = db.get(SatelliteScene, scene_id)
    if not scn or scn.incident_id != incident_id:
        raise ValueError("Satellite scene not found for this incident.")

    settings = get_settings()
    dest_dir = Path(settings.satellite_cache_dir) / incident_id
    res = await download_sentinel1_product(scn.scene_id, dest_dir)
    scn.download_status = res["status"]
    if res.get("local_path"):
        scn.local_path = res["local_path"]
    record_audit(
        db,
        action="satellite_scene_download_attempt",
        entity_type="SatelliteScene",
        entity_id=scn.id,
        incident_id=incident_id,
        actor_role=actor_role,
        details={"status": res["status"], "error": res.get("error")},
    )
    db.commit()
    return res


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
    Supports:
    - GeoJSON model polygon ingestion (`geojson_submission`)
    - Local SAR GeoTIFF preprocessing, dB calibration, speckle smoothing, Otsu/change thresholding,
      raster-to-PostGIS vectorization (`local_sar_geotiff`)
    - Explicit availability failure when CDSE credentials or raster inputs are missing (never fabricates results).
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

    if mode == "cdse_product":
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

    # Mode: local_sar_geotiff — Real Rasterio/NumPy SAR processing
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
            post_db, valid_mask = _to_db(post_raw, post_src.nodata)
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
                    pre_db, pre_valid = _to_db(pre_aligned, pre_src.nodata)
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


def run_validation_comparison(
    db: Session,
    incident_id: str,
    reference_product_name: str,
    reference_geojson: Dict[str, Any],
    flood_result_id: Optional[str] = None,
    reference_source_url: Optional[str] = None,
    notes: Optional[str] = None,
    actor_role: str = "operator",
) -> ValidationRun:
    """
    Strictly isolated validation comparison (IoU, Precision, Recall, F1) between
    predicted FloodPolygons and an external reference product (e.g. Copernicus EMS).
    """
    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        raise ValueError("Incident not found.")

    if reference_geojson.get("type") == "FeatureCollection":
        ref_shapes = [validate_polygon_geojson(f.get("geometry") or f) for f in reference_geojson.get("features", [])]
        ref_union = unary_union(ref_shapes)
    elif reference_geojson.get("type") == "Feature":
        ref_union = validate_polygon_geojson(reference_geojson.get("geometry") or {})
    else:
        ref_union = validate_polygon_geojson(reference_geojson)

    stmt = select(FloodPolygon).where(
        FloodPolygon.incident_id == incident_id,
        FloodPolygon.data_role != "validation_reference",
    )
    if flood_result_id:
        stmt = stmt.where(FloodPolygon.flood_result_id == flood_result_id)
    pred_polys = db.execute(stmt).scalars().all()
    if not pred_polys:
        raise ValueError("No predicted flood polygons available to validate.")

    pred_union = unary_union([to_shape(p.geom) for p in pred_polys])

    # Project to World Mercator (meters) for area-accurate IoU/F1 metrics
    to_metric = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True).transform
    ref_m = shapely_transform(to_metric, ref_union)
    pred_m = shapely_transform(to_metric, pred_union)

    inter_area = ref_m.intersection(pred_m).area
    union_area = ref_m.union(pred_m).area
    iou = round(inter_area / union_area, 4) if union_area > 0 else 0.0
    precision = round(inter_area / pred_m.area, 4) if pred_m.area > 0 else 0.0
    recall = round(inter_area / ref_m.area, 4) if ref_m.area > 0 else 0.0
    f1 = round((2 * precision * recall) / (precision + recall), 4) if (precision + recall) > 0 else 0.0

    val_run = ValidationRun(
        id=new_id("val"),
        incident_id=incident_id,
        flood_result_id=flood_result_id or pred_polys[0].flood_result_id,
        reference_product_name=reference_product_name,
        reference_source_url=reference_source_url,
        data_role="validation_reference",
        iou=iou,
        f1_score=f1,
        precision=precision,
        recall=recall,
        status="completed",
        notes=notes or "Validation metrics computed strictly in isolated validation_runs table.",
    )
    db.add(val_run)
    record_audit(
        db,
        action="validation_run_completed",
        entity_type="ValidationRun",
        entity_id=val_run.id,
        incident_id=incident_id,
        actor_role=actor_role,
        details={"iou": iou, "f1_score": f1, "reference": reference_product_name},
    )
    db.commit()
    db.refresh(val_run)
    return val_run


def list_validation_runs(db: Session, incident_id: str) -> List[ValidationRun]:
    return (
        db.execute(
            select(ValidationRun)
            .where(ValidationRun.incident_id == incident_id)
            .order_by(desc(ValidationRun.created_at))
        )
        .scalars()
        .all()
    )
