import logging
from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import JSONResponse
import httpx

from app.core.config import get_settings
from app.providers.basemap import (
    BasemapStyleUpstreamError,
    get_english_vector_style,
    get_map_config,
)

logger = logging.getLogger("relief360.map")

router = APIRouter(prefix="/api/map", tags=["map"])


@router.get("/config")
def read_map_config():
    return get_map_config()


@router.get("/styles/{style_id}")
async def read_english_vector_style(style_id: str):
    """Serve OpenFreeMap vector styles with enforced English (name:en -> name:latin) labels."""
    try:
        style = await get_english_vector_style(style_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except BasemapStyleUpstreamError as exc:
        logger.warning("Failed to fetch upstream vector style %s: %s", style_id, exc)
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return JSONResponse(
        content=style,
        headers={"Cache-Control": "public, max-age=3600"},
    )


@router.get("/tiles/{z}/{x}/{y}")
async def proxy_custom_basemap_tile(z: int, x: int, y: int):
    """Backend tile proxy so private basemap keys never reach the frontend."""
    settings = get_settings()
    if not settings.basemap_custom_url:
        raise HTTPException(status_code=404, detail="Custom basemap URL not configured.")
    try:
        url = settings.basemap_custom_url.format(z=z, x=x, y=y)
    except (KeyError, IndexError, ValueError) as exc:
        logger.error("Invalid BASEMAP_CUSTOM_URL template: %s", exc)
        raise HTTPException(status_code=500, detail="Invalid custom basemap URL template.") from exc
    if not url.startswith(("http://", "https://")):
        raise HTTPException(status_code=500, detail="Custom basemap URL must use http:// or https://.")
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url)
    except httpx.TimeoutException as exc:
        logger.warning("Upstream basemap tile timed out (%s/%s/%s): %s", z, x, y, exc)
        raise HTTPException(status_code=504, detail="Upstream basemap tile request timed out.") from exc
    except httpx.RequestError as exc:
        logger.warning("Upstream basemap tile unreachable (%s/%s/%s): %s", z, x, y, exc)
        raise HTTPException(status_code=502, detail="Unable to reach upstream basemap tile provider.") from exc

    if resp.status_code != 200:
        raise HTTPException(status_code=resp.status_code, detail="Upstream basemap tile error.")
    return Response(
        content=resp.content,
        media_type=resp.headers.get("content-type", "image/png"),
        headers={"Cache-Control": "public, max-age=3600"},
    )


@router.get("/terrain/{z}/{x}/{y}")
async def proxy_terrain_tile(z: int, x: int, y: int):
    """Backend terrain DEM tile proxy so private terrain credentials stay server-side."""
    settings = get_settings()
    if not settings.terrain_tile_url:
        raise HTTPException(status_code=404, detail="Terrain tile URL not configured.")
    url = settings.terrain_tile_url.format(z=z, x=x, y=y)
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(url)
    if resp.status_code != 200:
        raise HTTPException(status_code=resp.status_code, detail="Upstream terrain tile error.")
    return Response(
        content=resp.content,
        media_type=resp.headers.get("content-type", "image/png"),
        headers={"Cache-Control": "public, max-age=3600"},
    )
