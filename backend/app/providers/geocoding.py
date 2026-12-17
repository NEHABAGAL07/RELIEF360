import asyncio
import time
from typing import Any, Dict, List, Optional
import httpx

from app.core.config import get_settings

_LAST_NOMINATIM_TS = 0.0
_LOCK = asyncio.Lock()


async def query_nominatim(
    query: str,
    country_codes: str = "in",
    limit: int = 8,
) -> Dict[str, Any]:
    """
    Query configured Nominatim geocoder respecting usage policy:
    valid User-Agent, >=1.1s rate limit between upstream calls, and explicit error reporting.
    Never invents coordinates if upstream fails or finds no match.
    """
    global _LAST_NOMINATIM_TS
    settings = get_settings()
    base_url = settings.nominatim_base_url.rstrip("/")
    headers = {"User-Agent": settings.nominatim_user_agent}

    params = {
        "q": query,
        "format": "jsonv2",
        "addressdetails": 1,
        "limit": limit,
    }
    if country_codes:
        params["countrycodes"] = country_codes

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
        bbox_raw = item.get("boundingbox")  # Nominatim: [south, north, west, east]
        bbox = None
        if bbox_raw and len(bbox_raw) == 4:
            south, north, west, east = [float(x) for x in bbox_raw]
            bbox = [west, south, east, north]
        results.append({
            "external_id": str(item.get("place_id", "")),
            "display_name": item.get("display_name", ""),
            "name": item.get("name") or item.get("display_name", "").split(",")[0],
            "feature_type": item.get("type") or item.get("class") or "place",
            "country": addr.get("country"),
            "state": addr.get("state") or addr.get("region"),
            "district": addr.get("state_district") or addr.get("county") or addr.get("city"),
            "lat": float(item["lat"]),
            "lon": float(item["lon"]),
            "bbox": bbox,
            "attribution": "OpenStreetMap Nominatim",
        })

    return {
        "status": "ok" if results else "no_results",
        "results": results,
    }
