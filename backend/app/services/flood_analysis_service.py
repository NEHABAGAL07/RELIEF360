from datetime import datetime, timezone
import os
from typing import Any, Dict, List, Optional
from geoalchemy2.shape import from_shape, to_shape
from shapely.ops import unary_union
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.geospatial import (
    FloodPolygon,
    FloodResult,
    InfrastructureAsset,
    PopulationExposure,
    ProcessingJob,
    RoadSegment,
    Settlement,
)
from app.models.incident import DisasterIncident, new_id
from app.repositories import GeospatialRepository, is_postgresql_session, transactional
from app.services.cache_service import invalidate_dashboard_cache
from app.services.geometry_utils import compute_geodesic_area_km2, validate_polygon_geojson
from app.services.incident_service import record_audit
from app.services.population_exposure_service import (
    compute_population_exposure,
    serialize_population_exposure,
)


def _compute_flood_union_shape(db: Session, incident_id: str):
    flood_polys = db.execute(
        select(FloodPolygon).where(
            FloodPolygon.incident_id == incident_id,
            FloodPolygon.data_role != "validation_reference",
        )
    ).scalars().all()
    geoms = []
    for fp in flood_polys:
        if fp.geom is None:
            continue
        shp = to_shape(fp.geom)
        if not shp.is_valid:
            from shapely.validation import make_valid

            shp = make_valid(shp)
        if not shp.is_empty:
            geoms.append(shp)
    return unary_union(geoms) if geoms else None


def compute_exposure_intersections(
    db: Session,
    incident_id: str,
    actor_role: str = "operator",
    auto_commit: bool = True,
) -> Dict[str, Any]:
    """
    Intersect mapped flood polygons (excluding validation_reference products) against
    pre-event infrastructure, roads, settlements, and permitted population datasets.

    Executes intersections inside PostgreSQL/PostGIS using GiST spatial indexes when
    backed by PostgreSQL, never overwriting ``field_damage_status``.
    """
    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        raise ValueError("Incident not found.")

    geo_repo = GeospatialRepository(db)
    use_postgis = is_postgresql_session(db)

    if use_postgis:
        if not geo_repo.has_non_validation_flood_polygons(incident_id):
            return {
                "status": "not_analyzed",
                "message": "No flood polygons available for exposure computation.",
                "buildings_exposed": None,
                "roads_exposed": None,
                "settlements_exposed": None,
            }
        with transactional(db, auto_commit=auto_commit):
            stats = geo_repo.update_flood_exposure_in_postgis(incident_id)
            settings = get_settings()
            raster_ready = (
                settings.population_dataset_provider != "none"
                and bool(settings.population_raster_path)
                and os.path.exists(settings.population_raster_path)
            )
            flood_union = _compute_flood_union_shape(db, incident_id) if raster_ready else None
            pop_rec = compute_population_exposure(db, inc, flood_union)
            record_audit(
                db,
                action="exposure_recomputed",
                entity_type="DisasterIncident",
                entity_id=incident_id,
                incident_id=incident_id,
                actor_role=actor_role,
                details={
                    **stats,
                    "population_status": pop_rec.status,
                    "engine": "postgis",
                },
            )
        return {
            "status": "completed",
            **stats,
            "population": serialize_population_exposure(pop_rec),
        }

    # In-memory / mock fallback when not running against PostgreSQL/PostGIS
    flood_union = _compute_flood_union_shape(db, incident_id)
    if flood_union is None:
        return {
            "status": "not_analyzed",
            "message": "No valid non-empty flood polygons available for exposure computation.",
            "buildings_exposed": None,
            "roads_exposed": None,
            "settlements_exposed": None,
        }

    with transactional(db, auto_commit=auto_commit):
        assets = db.execute(
            select(InfrastructureAsset).where(InfrastructureAsset.incident_id == incident_id)
        ).scalars().all()
        exposed_assets = 0
        for asset in assets:
            if asset.geom is None:
                continue
            shp = to_shape(asset.geom)
            if not shp.is_empty and flood_union.intersects(shp):
                asset.exposure_status = "potentially_exposed"
                exposed_assets += 1
            else:
                asset.exposure_status = "unexposed"

        roads = db.execute(
            select(RoadSegment).where(RoadSegment.incident_id == incident_id)
        ).scalars().all()
        exposed_roads = 0
        exposed_road_km = 0.0
        for rd in roads:
            if rd.geom is None:
                continue
            shp = to_shape(rd.geom)
            if not shp.is_empty and flood_union.intersects(shp):
                rd.flood_exposed = True
                exposed_roads += 1
                exposed_road_km += (rd.length_m or 0.0) / 1000.0
            else:
                rd.flood_exposed = False

        settlements = db.execute(
            select(Settlement).where(Settlement.incident_id == incident_id)
        ).scalars().all()
        exposed_settlements = 0
        for stl in settlements:
            geom_col = stl.boundary_geom if stl.boundary_geom is not None else stl.geom
            if geom_col is None:
                continue
            shp = to_shape(geom_col)
            if not shp.is_empty and flood_union.intersects(shp):
                stl.exposure_status = "potentially_exposed"
                exposed_settlements += 1
            else:
                stl.exposure_status = "unexposed"

        pop_rec = compute_population_exposure(db, inc, flood_union)
        record_audit(
            db,
            action="exposure_recomputed",
            entity_type="DisasterIncident",
            entity_id=incident_id,
            incident_id=incident_id,
            actor_role=actor_role,
            details={
                "exposed_assets": exposed_assets,
                "exposed_roads": exposed_roads,
                "exposed_settlements": exposed_settlements,
                "population_status": pop_rec.status,
                "engine": "shapely_fallback",
            },
        )

    return {
        "status": "completed",
        "exposed_assets": exposed_assets,
        "exposed_roads": exposed_roads,
        "exposed_road_km": round(exposed_road_km, 2),
        "exposed_settlements": exposed_settlements,
        "population": serialize_population_exposure(pop_rec),
    }


def store_flood_geojson_result(
    db: Session,
    incident_id: str,
    features: List[Dict[str, Any]],
    source_data: str,
    pipeline_version: str,
    confidence: Optional[float] = None,
    methodology: str = "GeoJSON flood extent ingestion",
    limitations: str = "Satellite-derived extent does not confirm structural damage.",
    is_demo: bool = False,
    data_role: str = "model_estimate",
    actor_role: str = "operator",
) -> FloodResult:
    """
    Persist flood analysis polygons with full provenance and atomically compute
    GIS exposure intersections. Rejects validation_reference data_role here.
    """
    if data_role == "validation_reference":
        raise ValueError("Validation-reference products cannot be stored as FloodResult model outputs.")

    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        raise ValueError("Incident not found.")

    with transactional(db):
        now = datetime.now(timezone.utc)
        job = ProcessingJob(
            id=new_id("job"),
            incident_id=incident_id,
            job_type="flood_analysis",
            status="completed",
            progress_pct=100,
            stage="completed",
            pipeline_version=pipeline_version,
            is_demo=is_demo or inc.is_demo,
            started_at=now,
            completed_at=now,
        )
        db.add(job)
        db.flush()

        total_area = 0.0
        parsed_polys = []
        for feat in features:
            geom_dict = feat.get("geometry") or feat
            shp = validate_polygon_geojson(geom_dict)
            area_km2 = compute_geodesic_area_km2(shp)
            total_area += area_km2
            props = feat.get("properties") or {}
            parsed_polys.append((shp, area_km2, props.get("severity_class", "moderate"), props.get("confidence", confidence)))

        fres = FloodResult(
            id=new_id("fld"),
            incident_id=incident_id,
            job_id=job.id,
            source_data=source_data,
            processing_timestamp=now,
            status="completed",
            pipeline_version=pipeline_version,
            total_area_km2=round(total_area, 4),
            confidence=confidence,
            methodology=methodology,
            limitations=limitations,
            is_demo=is_demo or inc.is_demo,
            data_role="demo" if (is_demo or inc.is_demo) else data_role,
        )
        db.add(fres)
        db.flush()

        for shp, area_km2, sev, conf in parsed_polys:
            db.add(
                FloodPolygon(
                    id=new_id("fpoly"),
                    flood_result_id=fres.id,
                    incident_id=incident_id,
                    geom=from_shape(shp, srid=4326),
                    area_km2=area_km2,
                    severity_class=sev,
                    confidence=conf,
                    source_data=source_data,
                    processing_timestamp=now,
                    pipeline_version=pipeline_version,
                    is_demo=fres.is_demo,
                    data_role=fres.data_role,
                )
            )

        inc.analysis_status = "completed"
        avail = dict(inc.data_availability or {})
        avail["analysis"] = "completed_demo" if fres.is_demo else "completed"
        inc.data_availability = avail

        db.flush()
        compute_exposure_intersections(db, incident_id, actor_role=actor_role, auto_commit=False)

    invalidate_dashboard_cache()
    db.refresh(fres)
    return fres


def get_detailed_impact_summary(db: Session, incident_id: str) -> Optional[Dict[str, Any]]:
    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        return None

    flood_res = db.execute(
        select(FloodResult)
        .where(FloodResult.incident_id == incident_id)
        .order_by(desc(FloodResult.processing_timestamp))
    ).scalars().first()

    assets = db.execute(
        select(InfrastructureAsset).where(InfrastructureAsset.incident_id == incident_id)
    ).scalars().all()
    roads = db.execute(
        select(RoadSegment).where(RoadSegment.incident_id == incident_id)
    ).scalars().all()
    settlements = db.execute(
        select(Settlement).where(Settlement.incident_id == incident_id)
    ).scalars().all()
    pop_res = db.execute(
        select(PopulationExposure)
        .where(PopulationExposure.incident_id == incident_id)
        .order_by(desc(PopulationExposure.processing_timestamp))
    ).scalars().first()

    has_flood = flood_res is not None and flood_res.status == "completed"
    total_road_km = round(sum((r.length_m or 0.0) for r in roads) / 1000.0, 2)
    exposed_road_km = round(sum((r.length_m or 0.0) for r in roads if r.flood_exposed) / 1000.0, 2) if has_flood else None

    def _count_type(atype: str) -> Dict[str, Any]:
        items = [a for a in assets if a.asset_type == atype]
        return {
            "total": len(items),
            "potentially_exposed": sum(1 for a in items if a.exposure_status == "potentially_exposed") if has_flood else None,
            "field_damaged_or_destroyed": sum(1 for a in items if a.field_damage_status in ("damaged", "destroyed")),
        }

    return {
        "incident_id": inc.id,
        "is_demo": inc.is_demo,
        "data_role": inc.data_role,
        "flood_analysis": {
            "status": flood_res.status if flood_res else "Not analyzed",
            "total_area_km2": flood_res.total_area_km2 if flood_res else None,
            "confidence": flood_res.confidence if flood_res else None,
            "pipeline_version": flood_res.pipeline_version if flood_res else None,
            "processing_method": flood_res.processing_method if flood_res else None,
            "source_data": flood_res.source_data if flood_res else None,
            "acquisition_date": flood_res.acquisition_date.isoformat() if flood_res and flood_res.acquisition_date else None,
            "processing_timestamp": flood_res.processing_timestamp.isoformat() if flood_res else None,
            "methodology": flood_res.methodology if flood_res else None,
            "uncertainty_notes": flood_res.uncertainty_notes if flood_res else None,
            "provenance": flood_res.provenance if flood_res else None,
            "limitations": flood_res.limitations if flood_res else "Flood analysis not yet executed.",
            "is_demo": flood_res.is_demo if flood_res else inc.is_demo,
            "data_role": flood_res.data_role if flood_res else inc.data_role,
        },
        "infrastructure": {
            "buildings": _count_type("building"),
            "bridges": _count_type("bridge"),
            "hospitals": _count_type("hospital"),
            "shelters": _count_type("shelter"),
            "schools": _count_type("school"),
            "government_buildings": _count_type("government"),
            "critical_infrastructure": _count_type("critical_infra"),
        },
        "roads": {
            "total_segments": len(roads),
            "total_length_km": total_road_km,
            "exposed_segments": sum(1 for r in roads if r.flood_exposed) if has_flood else None,
            "exposed_length_km": exposed_road_km,
            "blocked_or_destroyed": sum(1 for r in roads if r.operational_status in ("blocked", "destroyed")),
        },
        "settlements": {
            "total": len(settlements),
            "potentially_exposed": sum(1 for s in settlements if s.exposure_status == "potentially_exposed") if has_flood else None,
            "isolated": sum(1 for s in settlements if s.isolation_status == "isolated") if any(s.isolation_status != "not_analyzed" for s in settlements) else None,
        },
        "population": serialize_population_exposure(pop_res),
    }


def get_flood_progression(db: Session, incident_id: str) -> Optional[Dict[str, Any]]:
    """Return chronological flood analysis results for temporal progression tracking."""
    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        return None
    results = (
        db.execute(
            select(FloodResult)
            .where(FloodResult.incident_id == incident_id, FloodResult.data_role != "validation_reference")
            .order_by(FloodResult.acquisition_date.asc().nulls_last(), FloodResult.processing_timestamp.asc())
        )
        .scalars()
        .all()
    )
    timeline = []
    prev_area: Optional[float] = None
    for r in results:
        delta = (
            round(r.total_area_km2 - prev_area, 4)
            if (r.total_area_km2 is not None and prev_area is not None)
            else None
        )
        if r.total_area_km2 is not None:
            prev_area = r.total_area_km2
        timeline.append(
            {
                "id": r.id,
                "status": r.status,
                "source_data": r.source_data,
                "acquisition_date": r.acquisition_date.isoformat() if r.acquisition_date else None,
                "processing_timestamp": r.processing_timestamp.isoformat(),
                "processing_method": r.processing_method or r.pipeline_version,
                "total_area_km2": r.total_area_km2,
                "area_delta_km2": delta,
                "confidence": r.confidence,
                "provenance": r.provenance,
                "is_demo": r.is_demo,
                "data_role": r.data_role,
            }
        )
    return {
        "incident_id": inc.id,
        "is_demo": inc.is_demo,
        "count": len(timeline),
        "progression": timeline,
    }
