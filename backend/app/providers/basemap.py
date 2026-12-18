import asyncio
import copy
import time
from typing import Any, Dict, List, Optional, Tuple
import httpx
from pydantic import BaseModel

from app.core.config import get_settings

OPENFREEMAP_STYLE_URLS: Dict[str, str] = {
    "dark": "https://tiles.openfreemap.org/styles/dark",
    "liberty": "https://tiles.openfreemap.org/styles/liberty",
    "positron": "https://tiles.openfreemap.org/styles/positron",
    "fiord": "https://tiles.openfreemap.org/styles/fiord",
}

# Prioritizes explicit English OSM names (name:en), then OpenMapTiles/OSM Latin
# transliterations (name:latin, name:ja-Latn, name:ko-Latn, name:sr-Latn), and
# falls back to name only when no English/Latin field exists. Intentionally avoids
# OpenMapTiles' name_en / name_int before name:latin because Planetiler copies
# un-transliterated native script into name_en/name_int when name:en is absent.
ENGLISH_TEXT_FIELD_EXPR: List[Any] = [
    "coalesce",
    ["get", "name:en"],
    ["get", "name:latin"],
    ["get", "name:ja-Latn"],
    ["get", "name:ko-Latn"],
    ["get", "name:sr-Latn"],
    ["get", "name"],
]

_STYLE_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}
_STYLE_CACHE_LOCK = asyncio.Lock()
_STYLE_CACHE_TTL_SECONDS = 3600.0


class BasemapStyleUpstreamError(Exception):
    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


class BasemapOption(BaseModel):
    id: str
    label: str
    kind: str  # vector | raster | satellite
    style_url: Optional[str] = None
    tiles: List[str]
    attribution: str
    max_zoom: int = 19
    is_satellite: bool = False
    requires_config: bool = False
    notice: str = ""


BASEMAP_CATALOG: Dict[str, BasemapOption] = {
    "osm_dark": BasemapOption(
        id="osm_dark",
        label="OpenFreeMap Dark (English Vector)",
        kind="vector",
        style_url="/api/map/styles/dark",
        tiles=["https://tiles.openfreemap.org/planet"],
        attribution="© OpenFreeMap · © OpenMapTiles · © OpenStreetMap contributors (ODbL)",
        max_zoom=19,
        is_satellite=False,
        notice=(
            "English vector basemap (name:en → name:latin fallback). "
            "Geographic context only; minor local POIs lacking OSM English/Latin tags keep native names."
        ),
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
        label="OpenFreeMap Liberty (English Light)",
        kind="vector",
        style_url="/api/map/styles/liberty",
        tiles=["https://tiles.openfreemap.org/planet"],
        attribution="© OpenFreeMap · © OpenMapTiles · © OpenStreetMap contributors (ODbL)",
        max_zoom=19,
        is_satellite=False,
        notice=(
            "English light vector basemap with terrain relief (name:en → name:latin fallback). "
            "Geographic orientation only."
        ),
    ),
}


def _is_route_shield_layer(layer: Dict[str, Any]) -> bool:
    layer_id = str(layer.get("id") or "").lower()
    if any(token in layer_id for token in ("shield", "highway_ref", "highway_name_motorway")):
        return True
    text_field = (layer.get("layout") or {}).get("text-field")
    serialized = str(text_field)
    return "get', 'ref'" in serialized and "name" not in serialized


def _apply_dark_operational_palette(style: Dict[str, Any]) -> None:
    layers = style.get("layers") or []
    existing_ids = {l.get("id") for l in layers}
    has_openmaptiles = "openmaptiles" in (style.get("sources") or {})

    for layer in layers:
        lid = str(layer.get("id") or "")
        paint = layer.setdefault("paint", {})
        if lid == "background":
            paint["background-color"] = "#080909"
        elif lid == "water":
            paint["fill-color"] = "#0E2419"
        elif lid == "waterway":
            paint["line-color"] = "#183D2B"
        elif lid == "water_name":
            paint["text-color"] = "#FFFFFF"
            paint["text-halo-color"] = "#0E2419"
            paint["text-halo-width"] = 1.2
        elif lid in ("boundary_country_z0-4", "boundary_country_z5-"):
            paint["line-color"] = "#A5AAA6"
        elif lid == "boundary_state":
            paint["line-color"] = "#24563B"
        elif lid.startswith("place_country_"):
            paint["text-color"] = "#FFFFFF"
            paint["text-halo-color"] = "#080909"
        elif lid == "place_state":
            paint["text-color"] = "#F5F5F2"
            paint["text-halo-color"] = "#080909"
        elif lid in ("place_city_large", "place_city"):
            paint["text-color"] = "#FFFFFF"
            paint["text-halo-color"] = "#080909"
        elif lid in ("place_town", "place_village", "place_suburb", "place_other"):
            paint["text-color"] = "#A5AAA6"
            paint["text-halo-color"] = "#080909"
        elif lid == "highway_name_other":
            paint["text-color"] = "#A5AAA6"
            paint["text-halo-color"] = "#080909"
        elif lid == "highway_name_motorway":
            paint["text-color"] = "#F5F5F2"

    extra_layers: List[Dict[str, Any]] = []
    if has_openmaptiles and "waterway_line_label" not in existing_ids:
        extra_layers.append(
            {
                "id": "waterway_line_label",
                "type": "symbol",
                "source": "openmaptiles",
                "source-layer": "waterway",
                "minzoom": 10,
                "filter": ["in", ["get", "class"], ["literal", ["river", "canal"]]],
                "layout": {
                    "symbol-placement": "line",
                    "text-field": copy.deepcopy(ENGLISH_TEXT_FIELD_EXPR),
                    "text-font": ["Noto Sans Regular"],
                    "text-size": 11,
                    "text-max-angle": 30,
                },
                "paint": {
                    "text-color": "#FFFFFF",
                    "text-halo-color": "#0E2419",
                    "text-halo-width": 1.2,
                },
            }
        )
    if has_openmaptiles and "airport_label" not in existing_ids:
        extra_layers.append(
            {
                "id": "airport_label",
                "type": "symbol",
                "source": "openmaptiles",
                "source-layer": "aerodrome_label",
                "minzoom": 10,
                "layout": {
                    "text-field": copy.deepcopy(ENGLISH_TEXT_FIELD_EXPR),
                    "text-font": ["Noto Sans Regular"],
                    "text-size": 11,
                    "text-max-width": 9,
                    "text-padding": 4,
                },
                "paint": {
                    "text-color": "#FFFFFF",
                    "text-halo-color": "#8F252D",
                    "text-halo-width": 1.4,
                },
            }
        )
    if extra_layers:
        insert_at = next(
            (idx for idx, lyr in enumerate(layers) if str(lyr.get("id") or "").startswith("place_")),
            len(layers),
        )
        style["layers"] = layers[:insert_at] + extra_layers + layers[insert_at:]


def enforce_english_map_style(style_json: Dict[str, Any], style_id: str = "dark") -> Dict[str, Any]:
    """Rewrite all non-shield MapLibre symbol layers to render English/Latin labels only."""
    transformed = copy.deepcopy(style_json)
    for layer in transformed.get("layers", []):
        if layer.get("type") != "symbol":
            continue
        layout = layer.get("layout")
        if not isinstance(layout, dict) or "text-field" not in layout:
            continue
        if _is_route_shield_layer(layer):
            continue
        layout["text-field"] = copy.deepcopy(ENGLISH_TEXT_FIELD_EXPR)

    if style_id == "dark":
        _apply_dark_operational_palette(transformed)

    metadata = dict(transformed.get("metadata") or {})
    metadata["relief360:language"] = "en"
    metadata["relief360:palette"] = "dark_operational" if style_id == "dark" else style_id
    transformed["metadata"] = metadata
    return transformed


async def get_english_vector_style(style_id: str) -> Dict[str, Any]:
    """Fetch, English-normalize, and cache OpenFreeMap vector styles cleanly."""
    clean_id = style_id.strip().lower()
    upstream_url = OPENFREEMAP_STYLE_URLS.get(clean_id)
    if not upstream_url:
        raise ValueError(f"Unsupported basemap style '{style_id}'.")

    now = time.monotonic()
    cached = _STYLE_CACHE.get(clean_id)
    if cached and (now - cached[0]) < _STYLE_CACHE_TTL_SECONDS:
        return copy.deepcopy(cached[1])

    settings = get_settings()
    headers = {"User-Agent": settings.nominatim_user_agent}
    async with _STYLE_CACHE_LOCK:
        cached = _STYLE_CACHE.get(clean_id)
        if cached and (time.monotonic() - cached[0]) < _STYLE_CACHE_TTL_SECONDS:
            return copy.deepcopy(cached[1])
        try:
            async with httpx.AsyncClient(timeout=10.0, headers=headers) as client:
                resp = await client.get(upstream_url)
        except httpx.TimeoutException as exc:
            raise BasemapStyleUpstreamError("Upstream map style request timed out.", status_code=504) from exc
        except httpx.RequestError as exc:
            raise BasemapStyleUpstreamError("Unable to reach upstream map style provider.", status_code=502) from exc

        if resp.status_code != 200:
            raise BasemapStyleUpstreamError(
                f"Upstream map style provider returned HTTP {resp.status_code}.",
                status_code=502 if resp.status_code >= 500 else resp.status_code,
            )

        raw_style = resp.json()
        english_style = enforce_english_map_style(raw_style, style_id=clean_id)
        _STYLE_CACHE[clean_id] = (time.monotonic(), english_style)
        return copy.deepcopy(english_style)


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
            active_id = "osm_dark"

    if active_id not in {o.id for o in options}:
        active_id = "osm_dark"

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
