from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from geoalchemy2.shape import from_shape
from shapely.geometry import Point
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.incident import Place, new_id
from app.providers.geocoding import query_nominatim


def _serialize_place(p: Place) -> Dict[str, Any]:
    return {
        "id": p.id,
        "display_name": p.display_name,
        "name": p.name,
        "feature_type": p.feature_type,
        "country": p.country,
        "state": p.state,
        "district": p.district,
        "lat": p.lat,
        "lon": p.lon,
        "bbox": p.bbox,
        "provider": p.provider,
        "attribution": p.attribution,
    }


async def search_places(
    db: Session,
    q: str,
    country_codes: str = "in",
    limit: int = 8,
) -> Dict[str, Any]:
    cleaned = q.strip()
    if len(cleaned) < 2:
        return {"query": cleaned, "status": "invalid", "ambiguous": False, "results": [], "error": "Enter at least 2 characters."}

    norm = cleaned.lower()
    settings = get_settings()

    # Check cache first to respect Nominatim rate limits
    cached = db.execute(
        select(Place)
        .where(Place.normalized_query == norm, Place.provider == settings.geocoding_provider)
        .limit(limit)
    ).scalars().all()
    if cached:
        return {
            "query": cleaned,
            "status": "ok",
            "cached": True,
            "ambiguous": len(cached) > 1,
            "results": [_serialize_place(c) for c in cached],
        }

    upstream = await query_nominatim(cleaned, country_codes=country_codes, limit=limit)
    if upstream["status"] == "error":
        return {
            "query": cleaned,
            "status": "error",
            "cached": False,
            "ambiguous": False,
            "results": [],
            "error": upstream["error"],
        }

    if not upstream["results"]:
        return {
            "query": cleaned,
            "status": "no_results",
            "cached": False,
            "ambiguous": False,
            "results": [],
            "error": f"No geographic matches found for '{cleaned}'. Try adding state or district name.",
        }

    saved: List[Dict[str, Any]] = []
    now = datetime.now(timezone.utc)
    for r in upstream["results"]:
        place = Place(
            id=new_id("plc"),
            normalized_query=norm,
            display_name=r["display_name"][:510],
            name=r["name"][:250],
            feature_type=str(r["feature_type"])[:60],
            country=r.get("country"),
            state=r.get("state"),
            district=r.get("district"),
            lat=r["lat"],
            lon=r["lon"],
            bbox=r.get("bbox"),
            centroid_geom=from_shape(Point(r["lon"], r["lat"]), srid=4326),
            provider=settings.geocoding_provider,
            external_id=r.get("external_id"),
            attribution=r.get("attribution", "OpenStreetMap Nominatim"),
            cached_at=now,
        )
        db.add(place)
        db.flush()
        saved.append(_serialize_place(place))

    db.commit()
    return {
        "query": cleaned,
        "status": "ok",
        "cached": False,
        "ambiguous": len(saved) > 1,
        "results": saved,
    }


def get_place_by_id(db: Session, place_id: str) -> Optional[Dict[str, Any]]:
    place = db.get(Place, place_id)
    if not place:
        return None
    return _serialize_place(place)
