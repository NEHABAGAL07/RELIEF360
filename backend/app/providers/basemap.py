from typing import Dict, List
from pydantic import BaseModel

from app.core.config import get_settings


class BasemapOption(BaseModel):
    id: str
    label: str
    kind: str  # vector | raster | satellite
    tiles: List[str]
    attribution: str
    max_zoom: int = 19
    is_satellite: bool = False
    requires_config: bool = False
    notice: str = ""


BASEMAP_CATALOG: Dict[str, BasemapOption] = {
    "carto_dark": BasemapOption(
        id="carto_dark",
        label="CARTO Dark Matter (Operational)",
        kind="raster",
        tiles=[
            "https://a.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}@2x.png",
            "https://b.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}@2x.png",
            "https://c.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}@2x.png",
        ],
        attribution="© OpenStreetMap contributors © CARTO",
        max_zoom=19,
        is_satellite=False,
        notice="Basemap is for geographic context only; not analyzed satellite flood imagery.",
    ),
    "esri_world_imagery": BasemapOption(
        id="esri_world_imagery",
        label="Esri World Imagery (Reference Satellite)",
        kind="satellite",
        tiles=[
            "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        ],
        attribution="Tiles © Esri — Source: Esri, Maxar, Earthstar Geographics, and the GIS User Community",
        max_zoom=18,
        is_satellite=True,
        notice="Reference satellite basemap only. Flood extent comes strictly from RELIEF360 Sentinel-1/2 analysis.",
    ),
    "osm_standard": BasemapOption(
        id="osm_standard",
        label="OpenStreetMap Standard",
        kind="raster",
        tiles=["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
        attribution="© OpenStreetMap contributors (ODbL)",
        max_zoom=19,
        is_satellite=False,
        notice="Community street basemap for orientation only.",
    ),
}


def get_map_config() -> dict:
    """Return frontend-safe basemap and terrain config without exposing private keys."""
    settings = get_settings()
    active_id = settings.basemap_provider
    options = list(BASEMAP_CATALOG.values())

    if active_id == "custom_xyz":
        if settings.basemap_custom_url:
            custom = BasemapOption(
                id="custom_xyz",
                label="Configured Custom Basemap",
                kind="raster",
                # Proxy custom URLs through backend if configured so private tokens stay server-side
                tiles=["/api/map/tiles/{z}/{x}/{y}"],
                attribution=settings.basemap_attribution or "Configured Basemap Provider",
                max_zoom=18,
                is_satellite=False,
                notice="Served via RELIEF360 backend proxy.",
            )
            options.insert(0, custom)
        else:
            active_id = "carto_dark"

    if active_id not in {o.id for o in options}:
        active_id = "carto_dark"

    return {
        "default_basemap": active_id,
        "basemaps": [o.model_dump() for o in options],
        "terrain": {
            "enabled": bool(settings.terrain_tile_url),
            "tile_url": "/api/map/terrain/{z}/{x}/{y}" if settings.terrain_tile_url else None,
            "notice": (
                "Terrain elevation configured."
                if settings.terrain_tile_url
                else "3D terrain tiles not configured (TERRAIN_TILE_URL unset); globe/flat 2D views remain available."
            ),
        },
        "default_center": [78.9629, 22.5937],  # India center [lon, lat]
        "default_zoom": 4.3,
    }
