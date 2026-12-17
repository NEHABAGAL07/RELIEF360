import asyncio
import time
from typing import Any, Dict, List, Optional
import httpx

from app.core.config import get_settings

_LAST_NOMINATIM_TS = 0.0
_LOCK = asyncio.Lock()


def _pick_first(addr: Dict[str, Any], keys: tuple[str, ...]) -> Optional[str]:
    for k in keys:
        val = addr.get(k)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return None


async def query_nominatim(
    query: str,
    country_codes: str = "",
    limit: int = 8,
) -> Dict[str, Any]:
    """
    Query configured Nominatim geocoder in English globally while respecting
    usage policy (valid User-Agent, >=1.1s rate limit, explicit error reporting).
    Fetches an expanded candidate pool so downstream deduplication preserves top unique matches.
    """
    global _LAST_NOMINATIM_TS
    settings = get_settings()
    base_url = settings.nominatim_base_url.rstrip("/")
    headers = {
        "User-Agent": settings.nominatim_user_agent,
        "Accept-Language": "en",
    }

    fetch_limit = min(40, max(limit * 4, 20))
    params = {
        "q": query,
        "format": "jsonv2",
        "addressdetails": 1,
        "namedetails": 1,
        "accept-language": "en",
        "dedupe": 1,
        "limit": fetch_limit,
    }
    if country_codes.strip():
        params["countrycodes"] = country_codes.strip()

    async with _LOCK:
        elapsed = time.monotonic() - _LAST_NOMINATIM_TS
        wait_for = settings.geocoding_rate_limit_seconds - elapsed
        if wait_for > 0:
            await asyncio.sleep(wait_for)
        _LAST_NOMINATIM_TS = time.monotonic()

        try:
            async with httpx.AsyncClient(timeout=12.0, headers=headers) as client:
                resp = await client.get(f"{base_url}/search", params=params)
                if resp.status_code != 200:
                    return {
                        "status": "error",
                        "error": f"Geocoding upstream returned HTTP {resp.status_code}",
                        "results": [],
                    }
                items = resp.json()
        except Exception as exc:
            return {
                "status": "error",
                "error": f"Geocoding service unreachable: {exc}",
                "results": [],
            }

    results: List[Dict[str, Any]] = []
    for item in items:
        addr = item.get("address") or {}
        namedetails = item.get("namedetails") or {}
        bbox_raw = item.get("boundingbox")  # Nominatim: [south, north, west, east]
        bbox = None
        if bbox_raw and len(bbox_raw) == 4:
            south, north, west, east = [float(x) for x in bbox_raw]
            bbox = [west, south, east, north]

        english_name = (
            _pick_first(namedetails, ("name:en", "int_name", "name:latin", "name"))
            or item.get("name")
            or item.get("display_name", "").split(",")[0]
        )
        name = str(english_name).strip()
        district = _pick_first(addr, ("state_district", "district", "city", "county"))
        state = _pick_first(addr, ("state", "region"))
        city_or_town = _pick_first(
            addr, ("city", "town", "municipality", "suburb", "village", "hamlet")
        )
        raw_subdistrict = _pick_first(
            addr, ("subdistrict", "county", "city_district", "suburb", "tehsil")
        )
        subdistrict = (
            raw_subdistrict
            if raw_subdistrict
            and (not district or raw_subdistrict.lower() != district.lower())
            and raw_subdistrict.lower() != name.lower()
            else None
        )

        results.append({
            "external_id": str(item.get("place_id", "")),
            "display_name": item.get("display_name", ""),
            "name": name,
            "feature_type": item.get("type") or item.get("class") or "place",
            "category": item.get("category") or item.get("class") or "place",
            "country": addr.get("country"),
            "state": state,
            "district": district,
            "subdistrict": subdistrict,
            "city_or_town": city_or_town,
            "postcode": addr.get("postcode"),
            "importance": float(item.get("importance") or 0.0),
            "place_rank": int(item.get("place_rank") or 20),
            "lat": float(item["lat"]),
            "lon": float(item["lon"]),
            "bbox": bbox,
            "attribution": "OpenStreetMap Nominatim",
        })

    return {
        "status": "ok" if results else "no_results",
        "results": results,
    }
