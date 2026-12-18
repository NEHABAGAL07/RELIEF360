import json
import math
from typing import Any, Dict, Optional, Tuple
from geoalchemy2.elements import WKBElement, WKTElement
from geoalchemy2.shape import from_shape, to_shape
from pyproj import Geod
from shapely.geometry import MultiPolygon, Polygon, mapping, shape

_GEOD = Geod(ellps="WGS84")
DEFAULT_SRID = 4326


def validate_lon_lat(lon: float, lat: float) -> Tuple[float, float]:
    """Validate WGS84 longitude/latitude coordinates."""
    if not (math.isfinite(lon) and math.isfinite(lat)):
        raise ValueError("Longitude and latitude must be finite numbers.")
    if not (-180.0 <= lon <= 180.0 and -90.0 <= lat <= 90.0):
        raise ValueError("Coordinates out of WGS84 bounds: lon must be [-180, 180], lat [-90, 90].")
    return float(lon), float(lat)


def validate_bbox_bounds(minx: float, miny: float, maxx: float, maxy: float) -> Tuple[float, float, float, float]:
    """Validate a WGS84 bounding box [minx, miny, maxx, maxy]."""
    validate_lon_lat(minx, miny)
    validate_lon_lat(maxx, maxy)
    if minx >= maxx or miny >= maxy:
        raise ValueError("Invalid bbox bounds: min must be less than max")
    return float(minx), float(miny), float(maxx), float(maxy)


def make_point_wkb(lon: float, lat: float) -> WKBElement:
    """Build a SRID 4326 POINT WKBElement after validating WGS84 bounds."""
    from shapely.geometry import Point

    v_lon, v_lat = validate_lon_lat(lon, lat)
    return from_shape(Point(v_lon, v_lat), srid=DEFAULT_SRID)


def geom_to_geojson(geom: Any) -> Optional[Dict[str, Any]]:
    if geom is None:
        return None
    try:
        if isinstance(geom, (WKBElement, WKTElement)):
            shp = to_shape(geom)
            if shp.is_empty:
                return None
            return mapping(shp)
        if isinstance(geom, str):
            from shapely import wkt

            shp = wkt.loads(geom)
            if shp.is_empty:
                return None
            return mapping(shp)
        if hasattr(geom, "__geo_interface__"):
            return dict(geom.__geo_interface__)
    except Exception:
        return None
    return None


def geom_to_centroid_lonlat(geom: Any) -> Optional[list]:
    if geom is None:
        return None
    try:
        if isinstance(geom, (WKBElement, WKTElement)):
            shp = to_shape(geom)
            if shp.is_empty:
                return None
            pt = shp.centroid
            if pt.is_empty or not (math.isfinite(pt.x) and math.isfinite(pt.y)):
                return None
            return [round(pt.x, 6), round(pt.y, 6)]
    except Exception:
        return None
    return None


def geom_to_bbox(geom: Any) -> Optional[list]:
    if geom is None:
        return None
    try:
        if isinstance(geom, (WKBElement, WKTElement)):
            shp = to_shape(geom)
            if shp.is_empty:
                return None
            bounds = shp.bounds
            if len(bounds) != 4 or not all(math.isfinite(v) for v in bounds):
                return None
            minx, miny, maxx, maxy = bounds
            return [round(minx, 6), round(miny, 6), round(maxx, 6), round(maxy, 6)]
    except Exception:
        return None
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
    return validate_bbox_bounds(*parts)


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
    try:
        if tolerance and tolerance > 0 and isinstance(geom, (WKBElement, WKTElement)):
            shp = to_shape(geom)
            if shp.is_empty:
                return None
            return mapping(shp.simplify(tolerance, preserve_topology=True))
    except Exception:
        return None
    return geom_to_geojson(geom)
