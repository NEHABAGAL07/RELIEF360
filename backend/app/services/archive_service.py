from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from geoalchemy2.shape import from_shape
import httpx
from shapely.geometry import MultiPolygon, Point, Polygon
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.incident import DisasterIncident, IncidentSource, SavedIncident, new_id
from app.services.cache_service import invalidate_dashboard_cache
from app.services.incident_service import record_audit

# Verified historical Indian disaster reference records (official public metadata only;
# no fabricated flood polygons or synthetic damage counts).
VERIFIED_INDIA_HISTORICAL_RECORDS = [
    {
        "id": "inc_hist_assam_2022",
        "name": "Assam & Meghalaya Monsoon Floods (June 2022)",
        "hazard_type": "flood",
        "state": "Assam",
        "district": "Cachar / Morigaon / Barpeta",
        "place_names": ["Silchar", "Morigaon", "Barpeta", "Kaziranga"],
        "start_date": datetime(2022, 6, 14, 0, 0, tzinfo=timezone.utc),
        "end_date": datetime(2022, 6, 30, 0, 0, tzinfo=timezone.utc),
        "lat": 24.8333,
        "lon": 92.7789,
        "bbox": [92.40, 24.60, 93.10, 25.10],
        "description": "Severe Brahmaputra and Barak valley monsoon flooding affecting Silchar and central Assam districts (Historical Reference Record).",
        "severity": "high",
        "severity_evidence": "ASDMA / Copernicus EMS / ReliefWeb situation reports (June 2022).",
        "source_org": "ReliefWeb / ASDMA",
        "source_url": "https://reliefweb.int/disaster/fl-2022-000237-ind",
        "external_ref": "GLIDE-FL-2022-000237-IND",
    },
    {
        "id": "inc_hist_sikkim_2023",
        "name": "Sikkim South Lhonak GLOF & Teesta Floods (Oct 2023)",
        "hazard_type": "flood",
        "state": "Sikkim",
        "district": "Mangan / Gangtok / Pakyong",
        "place_names": ["Chungthang", "Singtam", "Rangpo", "Teesta Basin"],
        "start_date": datetime(2023, 10, 4, 0, 0, tzinfo=timezone.utc),
        "end_date": datetime(2023, 10, 12, 0, 0, tzinfo=timezone.utc),
        "lat": 27.6000,
        "lon": 88.6450,
        "bbox": [88.35, 27.10, 88.85, 27.95],
        "description": "Glacial lake outburst flood (South Lhonak Lake) triggering flash floods along the Teesta River corridor (Historical Reference Record).",
        "severity": "critical",
        "severity_evidence": "NDMA / NRSC / CWC official situation bulletins (Oct 2023).",
        "source_org": "NDMA / NRSC",
        "source_url": "https://ndma.gov.in/",
        "external_ref": "NDMA-SIKKIM-GLOF-2023",
    },
    {
        "id": "inc_hist_wayanad_2024",
        "name": "Wayanad Mundakkai–Chooralmala Landslides (July 2024)",
        "hazard_type": "landslide",
        "state": "Kerala",
        "district": "Wayanad",
        "place_names": ["Mundakkai", "Chooralmala", "Meppadi"],
        "start_date": datetime(2024, 7, 30, 0, 0, tzinfo=timezone.utc),
        "end_date": datetime(2024, 8, 5, 0, 0, tzinfo=timezone.utc),
        "lat": 11.4980,
        "lon": 76.1690,
        "bbox": [76.08, 11.42, 76.26, 11.58],
        "description": "Catastrophic rainfall-triggered debris-flow landslides in Wayanad district, Kerala (Reference-only hazard category; flood segmentation not applicable).",
        "severity": "critical",
        "severity_evidence": "KSDMA / IMD / NDMA official bulletins (July 2024).",
        "source_org": "KSDMA / NDMA",
        "source_url": "https://sdma.kerala.gov.in/",
        "external_ref": "KSDMA-WAYANAD-2024",
    },
    {
        "id": "inc_hist_kerala_2018",
        "name": "Kerala Monsoon Floods (August 2018)",
        "hazard_type": "flood",
        "state": "Kerala",
        "district": "Ernakulam / Thrissur / Alappuzha",
        "place_names": ["Aluva", "Chalakudy", "Chengannur", "Kuttanad"],
        "start_date": datetime(2018, 8, 8, 0, 0, tzinfo=timezone.utc),
        "end_date": datetime(2018, 8, 26, 0, 0, tzinfo=timezone.utc),
        "lat": 10.1076,
        "lon": 76.3516,
        "bbox": [76.15, 9.40, 76.65, 10.45],
        "description": "Widespread severe monsoon floods across Periyar, Chalakudy, and Pamba basins (Historical Reference Record).",
        "severity": "critical",
        "severity_evidence": "CWC / Copernicus EMS / Government of Kerala Post-Disaster Needs Assessment.",
        "source_org": "Copernicus EMS / CWC",
        "source_url": "https://mapping.emergency.copernicus.eu/",
        "external_ref": "CEMS-KERALA-2018",
    },
]


def seed_historical_reference_records(db: Session) -> int:
    """Idempotently insert verified historical India disaster reference records."""
    from geoalchemy2.shape import to_shape
    from app.services.incidents.hazard_footprints import (
        build_historical_footprint_geometry,
        should_upgrade_legacy_bbox_geometry,
    )

    added = 0
    for rec in VERIFIED_INDIA_HISTORICAL_RECORDS:
        existing = db.get(DisasterIncident, rec["id"])
        if existing:
            if existing.affected_area_geom is not None:
                try:
                    existing_shape = to_shape(existing.affected_area_geom)
                    if should_upgrade_legacy_bbox_geometry(rec["id"], existing_shape):
                        upgraded_poly = build_historical_footprint_geometry(rec["id"], rec["bbox"])
                        existing.affected_area_geom = from_shape(MultiPolygon([upgraded_poly]), srid=4326)
                except Exception:
                    pass
            continue

        poly = build_historical_footprint_geometry(rec["id"], rec["bbox"])
        inc = DisasterIncident(
            id=rec["id"],
            name=rec["name"],
            hazard_type=rec["hazard_type"],
            mode="historical",
            status="archived",
            start_date=rec["start_date"],
            end_date=rec["end_date"],
            date_precision="day",
            country="India",
            state=rec["state"],
            district=rec["district"],
            place_names=rec["place_names"],
            centroid_geom=from_shape(Point(rec["lon"], rec["lat"]), srid=4326),
            affected_area_geom=from_shape(MultiPolygon([poly]), srid=4326),
            description=rec["description"],
            severity=rec["severity"],
            severity_evidence=rec["severity_evidence"],
            is_demo=False,
            data_role="official_reported",
            analysis_status="not_started",
            data_availability={
                "incident_record": "available",
                "imagery": "not_checked",
                "analysis": "not_started" if rec["hazard_type"] == "flood" else "unsupported_hazard",
                "infrastructure": "not_loaded",
                "population": "unavailable",
            },
            limitations="Historical reference record only; satellite flood analysis not yet executed." if rec["hazard_type"] == "flood" else "Reference-record-only hazard category (flood pipeline applies to flood hazards).",
            provenance={"source_org": rec["source_org"], "historical_reconstruction": True},
        )
        db.add(inc)
        db.flush()
        db.add(
            IncidentSource(
                id=new_id("src"),
                incident_id=inc.id,
                source_organization=rec["source_org"],
                external_ref=rec["external_ref"],
                source_url=rec["source_url"],
                source_publication_date=rec["start_date"],
                official_verification_status="official_verified",
                summary=rec["severity_evidence"],
            )
        )
        added += 1
    if added:
        db.commit()
        invalidate_dashboard_cache()
    return added


async def ingest_usgs_india_earthquakes(
    db: Session,
    min_magnitude: float = 4.5,
    limit: int = 20,
    actor_role: str = "operator",
) -> Dict[str, Any]:
    """
    Live historical/recent earthquake ingestion adapter using USGS FDSN Event API
    (public, no API key required) scoped to India region.
    """
    url = "https://earthquake.usgs.gov/fdsnws/event/1/query"
    params = {
        "format": "geojson",
        "minlatitude": 6.0,
        "maxlatitude": 37.0,
        "minlongitude": 68.0,
        "maxlongitude": 98.0,
        "minmagnitude": min_magnitude,
        "limit": limit,
        "orderby": "time",
    }
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(url, params=params)
            if resp.status_code != 200:
                return {"status": "error", "error": f"USGS API HTTP {resp.status_code}", "ingested": 0}
            data = resp.json()
    except Exception as exc:
        return {"status": "error", "error": f"USGS API unreachable: {exc}", "ingested": 0}

    features = data.get("features", [])
    ingested = 0
    for feat in features:
        usgs_id = feat.get("id")
        props = feat.get("properties") or {}
        coords = (feat.get("geometry") or {}).get("coordinates") or []
        if not usgs_id or len(coords) < 2:
            continue
        inc_id = f"inc_usgs_{usgs_id}"
        if db.get(DisasterIncident, inc_id):
            continue
        lon, lat = float(coords[0]), float(coords[1])
        mag = props.get("mag")
        t_ms = props.get("time")
        dt = datetime.fromtimestamp(t_ms / 1000.0, tz=timezone.utc) if t_ms else None
        place_str = props.get("place") or "India Region"

        inc = DisasterIncident(
            id=inc_id,
            name=f"M{mag} Earthquake — {place_str}",
            hazard_type="earthquake",
            mode="historical",
            status="archived",
            start_date=dt,
            date_precision="day",
            country="India",
            place_names=[place_str],
            centroid_geom=from_shape(Point(lon, lat), srid=4326),
            description=f"USGS earthquake catalog record: {props.get('title')}. Reference-record-only hazard.",
            severity="high" if (mag or 0) >= 6.0 else "moderate",
            severity_evidence=f"USGS Magnitude {mag}",
            is_demo=False,
            data_role="official_reported",
            analysis_status="unavailable",
            limitations="Reference-record-only hazard category (USGS catalog metadata).",
            provenance={"source": "USGS FDSN", "usgs_id": usgs_id},
        )
        db.add(inc)
        db.flush()
        db.add(
            IncidentSource(
                id=new_id("src"),
                incident_id=inc_id,
                source_organization="USGS Earthquake Hazards Program",
                external_ref=str(usgs_id),
                source_url=props.get("url"),
                source_publication_date=dt,
                official_verification_status="official_verified",
                summary=props.get("title"),
            )
        )
        ingested += 1

    if ingested:
        record_audit(db, "usgs_archive_ingested", "DisasterIncident", None, None, actor_role, {"ingested": ingested})
        db.commit()
        invalidate_dashboard_cache()

    return {"status": "ok", "source": "USGS FDSN", "fetched": len(features), "ingested": ingested}


def toggle_saved_incident(db: Session, incident_id: str, user_key: str = "default_operator", note: Optional[str] = None) -> Dict[str, Any]:
    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        raise ValueError("Incident not found.")
    existing = db.execute(
        select(SavedIncident).where(SavedIncident.user_key == user_key, SavedIncident.incident_id == incident_id)
    ).scalar_one_or_none()
    if existing:
        db.delete(existing)
        db.commit()
        return {"incident_id": incident_id, "saved": False}
    sav = SavedIncident(id=new_id("sav"), user_key=user_key, incident_id=incident_id, note=note)
    db.add(sav)
    db.commit()
    return {"incident_id": incident_id, "saved": True}


def list_saved_incident_ids(db: Session, user_key: str = "default_operator") -> List[str]:
    rows = db.execute(select(SavedIncident.incident_id).where(SavedIncident.user_key == user_key)).all()
    return [r[0] for r in rows]
