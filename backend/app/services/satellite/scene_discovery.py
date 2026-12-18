from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from geoalchemy2.shape import from_shape
from shapely import wkt as shapely_wkt
from shapely.geometry import MultiPolygon, Polygon
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.geospatial import SatelliteScene
from app.models.incident import DisasterIncident, new_id
from app.providers.satellite import discover_sentinel1_products, download_sentinel1_product
from app.services.geometry_utils import geom_to_bbox, geom_to_centroid_lonlat
from app.services.incident_service import record_audit


def parse_iso_dt(val: Optional[str]) -> Optional[datetime]:
    if not val:
        return None
    try:
        return datetime.fromisoformat(val.replace("Z", "+00:00"))
    except ValueError:
        return None


def incident_bbox(inc: DisasterIncident) -> Optional[List[float]]:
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

    bbox = incident_bbox(inc)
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
            acquisition_time=parse_iso_dt(prod.get("acquisition_start")),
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
