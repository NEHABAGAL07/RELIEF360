from __future__ import annotations

from typing import Any, Dict, List, Optional
from geoalchemy2.shape import to_shape
from pyproj import Transformer
from shapely.ops import transform as shapely_transform, unary_union
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.geospatial import FloodPolygon, ValidationRun
from app.models.incident import DisasterIncident, new_id
from app.services.geometry_utils import validate_polygon_geojson
from app.services.incident_service import record_audit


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
        ref_shapes = [
            validate_polygon_geojson(f.get("geometry") or f)
            for f in reference_geojson.get("features", [])
        ]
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
