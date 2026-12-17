<<<<<<< HEAD
=======
from datetime import datetime, timezone
import logging
from pathlib import Path
>>>>>>> 86141b654dd012b17c616003a3b45046332198ff
from typing import Any, Dict, List, Optional
import httpx

from app.core.config import get_settings

logger = logging.getLogger("relief360.satellite")

CDSE_TOKEN_URL = (
    "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
)


def get_cdse_availability_status() -> Dict[str, Any]:
    """Report CDSE catalogue/download readiness without exposing credentials."""
    settings = get_settings()
    has_client_creds = bool(settings.cdse_client_id and settings.cdse_client_secret)
    has_user_creds = bool(settings.cdse_username and settings.cdse_password)
    download_authorized = has_client_creds or has_user_creds
    return {
        "provider": settings.satellite_provider,
        "odata_url": settings.cdse_odata_url,
        "stac_url": settings.cdse_stac_url,
        "discovery_available": True,
        "download_authorized": download_authorized,
        "auth_mode": (
            "client_credentials"
            if has_client_creds
            else ("password" if has_user_creds else "unconfigured")
        ),
        "notice": (
            "CDSE credentials configured; authenticated product download enabled."
            if download_authorized
            else "CDSE credentials not configured. Public OData discovery works, but product download requires CDSE_CLIENT_ID/SECRET or CDSE_USERNAME/PASSWORD."
        ),
    }


async def fetch_cdse_access_token() -> Dict[str, Any]:
    """Acquire an OAuth2 access token from Copernicus Data Space Ecosystem."""
    settings = get_settings()
    if settings.cdse_client_id and settings.cdse_client_secret:
        form = {
            "grant_type": "client_credentials",
            "client_id": settings.cdse_client_id,
            "client_secret": settings.cdse_client_secret,
        }
    elif settings.cdse_username and settings.cdse_password:
        form = {
            "grant_type": "password",
            "client_id": "cdse-public",
            "username": settings.cdse_username,
            "password": settings.cdse_password,
        }
    else:
        return {
            "status": "credentials_required",
            "error": "CDSE download credentials are not configured in environment.",
            "access_token": None,
        }

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(CDSE_TOKEN_URL, data=form)
            if resp.status_code != 200:
                return {
                    "status": "auth_failed",
                    "error": f"CDSE token endpoint returned HTTP {resp.status_code}",
                    "access_token": None,
                }
            data = resp.json()
            return {
                "status": "ok",
                "access_token": data.get("access_token"),
                "expires_in": data.get("expires_in"),
            }
    except Exception as exc:
        return {
            "status": "error",
            "error": f"CDSE identity endpoint unreachable: {exc}",
            "access_token": None,
        }


def _normalize_odata_product(item: Dict[str, Any]) -> Dict[str, Any]:
    prod_id = item.get("Id")
    name = item.get("Name")
    content_date = item.get("ContentDate") or {}
    start_time = content_date.get("Start")
    end_time = content_date.get("End")
    size_bytes = item.get("ContentLength")
    online = item.get("Online")
    footprint = item.get("Footprint")

    attributes = item.get("Attributes") or []
    attr_map: Dict[str, Any] = {}
    for attr in attributes:
        aname = attr.get("Name")
        if aname and "Value" in attr:
            attr_map[aname] = attr.get("Value")
            continue
        for vkey in (
            "OData.CSC.StringAttribute",
            "OData.CSC.DoubleAttribute",
            "OData.CSC.IntegerAttribute",
        ):
            if vkey in attr and isinstance(attr[vkey], dict):
                attr_map[aname] = attr[vkey].get("Value")
                break

    rel_orbit = attr_map.get("relativeOrbitNumber")
    try:
        rel_orbit = int(rel_orbit) if rel_orbit is not None else None
    except (TypeError, ValueError):
        rel_orbit = None

    return {
        "product_id": prod_id,
        "product_name": name,
        "platform": attr_map.get("platformShortName", "Sentinel-1"),
        "product_type": attr_map.get("productType", "GRD"),
        "sensor_mode": attr_map.get("sensorOperationalMode", "IW"),
        "polarisation": attr_map.get("polarisationChannels") or attr_map.get("polarisation"),
        "orbit_direction": attr_map.get("orbitDirection"),
        "relative_orbit": rel_orbit,
        "acquisition_start": start_time,
        "acquisition_end": end_time,
        "product_size_mb": round(size_bytes / (1024 * 1024), 2)
        if isinstance(size_bytes, (int, float))
        else None,
        "online_availability": online,
        "footprint_wkt": footprint,
        "source_url": (
            f"https://catalogue.dataspace.copernicus.eu/odata/v1/Products({prod_id})/$value"
            if prod_id
            else None
        ),
        "provenance": {
            "catalogue": "Copernicus Data Space Ecosystem (CDSE) OData v1",
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "attributes": attr_map,
        },
    }


async def discover_sentinel1_products(
    bbox: Optional[List[float]] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    limit: int = 10,
    orbit_direction: Optional[str] = None,
    polarisation: Optional[str] = None,
    sensor_mode: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Query the official Copernicus Data Space Ecosystem (CDSE) OData catalogue
    for Sentinel-1 GRD products matching the requested bounding box and date range.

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
    if orbit_direction:
        od = orbit_direction.upper()
        filters.append(
            f"Attributes/OData.CSC.StringAttribute/any(s:s/Name eq 'orbitDirection' and s/OData.CSC.StringAttribute/Value eq '{od}')"
        )
    if sensor_mode:
        sm = sensor_mode.upper()
        filters.append(
            f"Attributes/OData.CSC.StringAttribute/any(s:s/Name eq 'sensorOperationalMode' and s/OData.CSC.StringAttribute/Value eq '{sm}')"
        )
    if polarisation:
        pol = polarisation.upper()
        filters.append(
            f"Attributes/OData.CSC.StringAttribute/any(s:s/Name eq 'polarisationChannels' and contains(s/OData.CSC.StringAttribute/Value,'{pol}'))"
        )

    if bbox and len(bbox) == 4:
        minx, miny, maxx, maxy = bbox
        wkt = f"POLYGON(({minx} {miny}, {maxx} {miny}, {maxx} {maxy}, {minx} {maxy}, {minx} {miny}))"
        filters.append(f"OData.CSC.Intersects(area=geography'SRID=4326;{wkt}')")

    query_filter = " and ".join(filters)
    params = {
        "$filter": query_filter,
        "$orderby": "ContentDate/Start desc",
        "$expand": "Attributes",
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
    products = [_normalize_odata_product(item) for item in raw_items]

    return {
        "status": "ok",
        "source": "Copernicus Data Space Ecosystem (CDSE) OData",
        "total_matched": len(products),
        "products": products,
    }


async def get_sentinel1_product_metadata(product_id: str) -> Dict[str, Any]:
    """Fetch full normalized metadata for a single CDSE Sentinel-1 product ID."""
    settings = get_settings()
    base_url = settings.cdse_odata_url.rstrip("/")
    url = f"{base_url}/Products({product_id})"
    try:
        async with httpx.AsyncClient(timeout=15.0, headers={"Accept": "application/json"}) as client:
            resp = await client.get(url, params={"$expand": "Attributes"})
            if resp.status_code == 404:
                return {"status": "not_found", "error": f"Product {product_id} not found on CDSE."}
            if resp.status_code != 200:
                return {"status": "error", "error": f"CDSE returned HTTP {resp.status_code}"}
            return {"status": "ok", "product": _normalize_odata_product(resp.json())}
    except Exception as exc:
        return {"status": "error", "error": f"CDSE metadata request failed: {exc}"}


async def download_sentinel1_product(product_id: str, dest_dir: Path) -> Dict[str, Any]:
    """
    Download an authorized online Sentinel-1 product from CDSE to local storage.
    Never fabricates files when credentials are missing or the product is offline.
    """
    meta_res = await get_sentinel1_product_metadata(product_id)
    if meta_res.get("status") != "ok":
        return {
            "status": "unavailable",
            "error": meta_res.get("error", "Product metadata unavailable."),
            "local_path": None,
        }

    product = meta_res["product"]
    if product.get("online_availability") is False:
        return {
            "status": "offline_on_cdse",
            "error": "Product is archived/offline in CDSE Long Term Archive; cannot stream immediately.",
            "product": product,
            "local_path": None,
        }

    token_res = await fetch_cdse_access_token()
    if token_res.get("status") != "ok" or not token_res.get("access_token"):
        return {
            "status": token_res.get("status", "credentials_required"),
            "error": token_res.get("error", "CDSE credentials required for product download."),
            "product": product,
            "local_path": None,
        }

    dest_dir.mkdir(parents=True, exist_ok=True)
    safe_name = f"{product_id}.zip"
    target_path = dest_dir / safe_name
    download_url = f"https://zipper.dataspace.copernicus.eu/odata/v1/Products({product_id})/$value"

    try:
        headers = {"Authorization": f"Bearer {token_res['access_token']}"}
        async with httpx.AsyncClient(timeout=120.0, follow_redirects=True) as client:
            async with client.stream("GET", download_url, headers=headers) as resp:
                if resp.status_code != 200:
                    return {
                        "status": "error",
                        "error": f"CDSE download returned HTTP {resp.status_code}",
                        "local_path": None,
                    }
                with target_path.open("wb") as fh:
                    async for chunk in resp.aiter_bytes(chunk_size=1024 * 256):
                        fh.write(chunk)
        return {
            "status": "downloaded",
            "product": product,
            "local_path": str(target_path),
            "size_bytes": target_path.stat().st_size,
        }
    except Exception as exc:
        if target_path.exists():
            target_path.unlink(missing_ok=True)
        return {
            "status": "error",
            "error": f"CDSE download failed: {exc}",
            "local_path": None,
        }
