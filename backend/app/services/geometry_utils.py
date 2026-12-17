import json
from typing import Any, Dict, Optional, Tuple
from geoalchemy2.elements import WKBElement, WKTElement
from geoalchemy2.shape import from_shape, to_shape
from pyproj import Geod
from shapely.geometry import MultiPolygon, Polygon, mapping, shape

_GEOD = Geod(ellps="WGS84")


def geom_to_geojson(geom: Any) -> Optional[Dict[str, Any]]:
    if geom is None:
        return None
    if isinstance(geom, (WKBElement, WKTElement)):
        shp = to_shape(geom)
        return mapping(shp)
    if isinstance(geom, str):
        # WKT fallback
        from shapely import wkt
        return mapping(wkt.loads(geom))
    if hasattr(geom, "__geo_interface__"):
        return dict(geom.__geo_interface__)
    return None


def geom_to_centroid_lonlat(geom: Any) -> Optional[list]:
    if geom is None:
        return None
    if isinstance(geom, (WKBElement, WKTElement)):
        pt = to_shape(geom).centroid
        return [round(pt.x, 6), round(pt.y, 6)]
    return None


def geom_to_bbox(geom: Any) -> Optional[list]:
    if geom is None:
        return None
    if isinstance(geom, (WKBElement, WKTElement)):
        minx, miny, maxx, maxy = to_shape(geom).bounds
        return [round(minx, 6), round(miny, 6), round(maxx, 6), round(maxy, 6)]
    return None


def geojson_to_wkb(geojson_dict: Dict[str, Any], force_multipolygon: bool = False) -> WKBElement:
    shp = shape(geojson_dict)
    if force_multipolygon and isinstance(shp, Polygon):
        shp = MultiPolygon([shp])
    return from_shape(shp, srid=4326)


def compute_geodesic_area_km2(shp: Any) -> float:
    """Compute accurate geodesic area on WGS84 ellipsoid in square kilometers."""
    if shp is None or shp.is_empty:
        return 0.0
    area_m2, _ = _GEOD.geometry_area_perimeter(shp)
    return round(abs(area_m2) / 1_000_000.0, 4)


def parse_bbox_param(bbox_str: Optional[str]) -> Optional[Tuple[float, float, float, float]]:
    if not bbox_str:
        return None
    parts = [float(p.strip()) for p in bbox_str.split(",")]
    if len(parts) != 4:
        raise ValueError("bbox must have 4 comma-separated floats: minx,miny,maxx,maxy")
    minx, miny, maxx, maxy = parts
    if minx >= maxx or miny >= maxy:
        raise ValueError("Invalid bbox bounds: min must be less than max")
    return (minx, miny, maxx, maxy)


def validate_polygon_geojson(geojson_dict: Dict[str, Any]) -> MultiPolygon:
    """Parse and validate a Polygon or MultiPolygon GeoJSON geometry in WGS84."""
    if not isinstance(geojson_dict, dict) or "type" not in geojson_dict:
        raise ValueError("Geometry must be a valid GeoJSON object with 'type'.")
    shp = shape(geojson_dict)
    if shp.is_empty:
        raise ValueError("Geometry cannot be empty.")
    if not shp.is_valid:
        from shapely.validation import make_valid

        shp = make_valid(shp)
    if isinstance(shp, Polygon):
        shp = MultiPolygon([shp])
    elif not isinstance(shp, MultiPolygon):
        raise ValueError(f"Expected Polygon or MultiPolygon geometry, got {shp.geom_type}.")
    minx, miny, maxx, maxy = shp.bounds
    if not (-180.0 <= minx <= maxx <= 180.0 and -90.0 <= miny <= maxy <= 90.0):
        raise ValueError("Geometry coordinates must be valid WGS84 lon/lat bounds.")
    return shp


def simplify_geom_geojson(geom: Any, tolerance: Optional[float] = None) -> Optional[Dict[str, Any]]:
    """Serialize geometry to GeoJSON, optionally preserving topology at given degree tolerance."""
    if geom is None:
        return None
    if tolerance and tolerance > 0 and isinstance(geom, (WKBElement, WKTElement)):
        shp = to_shape(geom).simplify(tolerance, preserve_topology=True)
        return mapping(shp)
    return geom_to_geojson(geom)
