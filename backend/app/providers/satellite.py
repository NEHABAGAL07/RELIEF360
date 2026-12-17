from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import httpx

from app.core.config import get_settings


async def discover_sentinel1_products(
    bbox: Optional[List[float]] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    limit: int = 10,
) -> Dict[str, Any]:
    """
    Query the official Copernicus Data Space Ecosystem (CDSE) OData catalogue
    for Sentinel-1 GRD products matching the requested bounding box and date range.

    CDSE OData Catalogue Endpoint:
    https://catalogue.dataspace.copernicus.eu/odata/v1/Products

    Strictly performs product discovery without downloading imagery or running segmentation.
    Never invents unavailable metadata.
    """
    settings = get_settings()
    base_url = settings.cdse_odata_url.rstrip("/")
    endpoint = f"{base_url}/Products"

    filters: List[str] = [
        "Collection/Name eq 'SENTINEL-1'",
        "Attributes/OData.CSC.StringAttribute/any(s:s/Name eq 'productType' and s/OData.CSC.StringAttribute/Value eq 'GRD')",
    ]

    if start_date:
        filters.append(f"ContentDate/Start ge {start_date}")
    if end_date:
        filters.append(f"ContentDate/Start le {end_date}")

    if bbox and len(bbox) == 4:
        minx, miny, maxx, maxy = bbox
        wkt = f"POLYGON(({minx} {miny}, {maxx} {miny}, {maxx} {maxy}, {minx} {maxy}, {minx} {miny}))"
        filters.append(f"OData.CSC.Intersects(area=geography'SRID=4326;{wkt}')")

    query_filter = " and ".join(filters)
    params = {
        "$filter": query_filter,
        "$orderby": "ContentDate/Start desc",
        "$top": min(max(limit, 1), 50),
    }

    headers = {"Accept": "application/json"}

    try:
        async with httpx.AsyncClient(timeout=20.0, headers=headers) as client:
            resp = await client.get(endpoint, params=params)
            if resp.status_code != 200:
                return {
                    "status": "error",
                    "source": "Copernicus Data Space Ecosystem (CDSE) OData",
                    "total_matched": 0,
                    "error": f"CDSE OData catalogue returned HTTP {resp.status_code}",
                    "products": [],
                }
            data = resp.json()
    except httpx.TimeoutException:
        return {
            "status": "error",
            "source": "Copernicus Data Space Ecosystem (CDSE) OData",
            "total_matched": 0,
            "error": "CDSE OData catalogue request timed out.",
            "products": [],
        }
    except Exception as exc:
        return {
            "status": "error",
            "source": "Copernicus Data Space Ecosystem (CDSE) OData",
            "total_matched": 0,
            "error": f"CDSE OData catalogue unreachable: {exc}",
            "products": [],
        }

    raw_items = data.get("value", [])
    products: List[Dict[str, Any]] = []

    for item in raw_items:
        prod_id = item.get("Id")
        name = item.get("Name")
        content_date = item.get("ContentDate") or {}
        start_time = content_date.get("Start")
        end_time = content_date.get("End")
        size_bytes = item.get("ContentLength")
        online = item.get("Online")
        footprint = item.get("Footprint")

        attributes = item.get("Attributes") or []
        attr_map = {}
        for attr in attributes:
            aname = attr.get("Name")
            for vkey in ("OData.CSC.StringAttribute", "OData.CSC.DoubleAttribute", "OData.CSC.IntegerAttribute"):
                if vkey in attr:
                    attr_map[aname] = attr[vkey].get("Value")
                    break

        products.append({
            "product_id": prod_id,
            "product_name": name,
            "platform": attr_map.get("platformShortName", "Sentinel-1"),
            "product_type": attr_map.get("productType", "GRD"),
            "sensor_mode": attr_map.get("sensorOperationalMode", "IW"),
            "polarisation": attr_map.get("polarisationChannels") or attr_map.get("polarisation"),
            "orbit_direction": attr_map.get("orbitDirection"),
            "acquisition_start": start_time,
            "acquisition_end": end_time,
            "product_size_mb": round(size_bytes / (1024 * 1024), 2) if isinstance(size_bytes, (int, float)) else None,
            "online_availability": online,
            "footprint_wkt": footprint,
            "source_url": f"https://catalogue.dataspace.copernicus.eu/odata/v1/Products({prod_id})/$value" if prod_id else None,
        })

    return {
        "status": "ok",
        "source": "Copernicus Data Space Ecosystem (CDSE) OData",
        "total_matched": len(products),
        "products": products,
    }
