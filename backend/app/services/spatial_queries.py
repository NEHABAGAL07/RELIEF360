"""
Standardized PostGIS (SRID 4326 / WGS84) SQLAlchemy expression builders.

All spatial predicates and metric calculations run inside PostgreSQL/PostGIS using
GiST spatial indexes and WGS84 spheroid ::geography casts instead of Python loops.
"""

from __future__ import annotations

import math
from typing import Any, Optional
from geoalchemy2 import Geography
from geoalchemy2 import functions as geo_func
from sqlalchemy import Float, cast, exists, select
from sqlalchemy.sql.elements import ColumnElement

DEFAULT_SRID = 4326


def _validate_lon_lat(lon: float, lat: float) -> tuple[float, float]:
    if not (math.isfinite(lon) and math.isfinite(lat)):
        raise ValueError("Longitude and latitude must be finite numbers.")
    if not (-180.0 <= lon <= 180.0 and -90.0 <= lat <= 90.0):
        raise ValueError("Coordinates out of WGS84 bounds: lon [-180, 180], lat [-90, 90].")
    return float(lon), float(lat)


def _validate_bbox(minx: float, miny: float, maxx: float, maxy: float) -> tuple[float, float, float, float]:
    _validate_lon_lat(minx, miny)
    _validate_lon_lat(maxx, maxy)
    if minx >= maxx or miny >= maxy:
        raise ValueError("Invalid bbox bounds: min must be strictly less than max.")
    return float(minx), float(miny), float(maxx), float(maxy)


def point_4326(lon: float, lat: float) -> ColumnElement[Any]:
    """Construct a PostGIS POINT geometry expression with SRID 4326."""
    v_lon, v_lat = _validate_lon_lat(lon, lat)
    return geo_func.ST_SetSRID(geo_func.ST_MakePoint(v_lon, v_lat), DEFAULT_SRID)


def envelope_4326(minx: float, miny: float, maxx: float, maxy: float) -> ColumnElement[Any]:
    """Construct a PostGIS bounding-box envelope geometry with SRID 4326."""
    x1, y1, x2, y2 = _validate_bbox(minx, miny, maxx, maxy)
    return geo_func.ST_MakeEnvelope(x1, y1, x2, y2, DEFAULT_SRID)


def intersects_envelope(
    geom_col: ColumnElement[Any],
    minx: float,
    miny: float,
    maxx: float,
    maxy: float,
) -> ColumnElement[bool]:
    """GiST-indexed bounding-box intersection filter."""
    return geo_func.ST_Intersects(geom_col, envelope_4326(minx, miny, maxx, maxy))


def contains_point(
    polygon_col: ColumnElement[Any],
    lon: float,
    lat: float,
) -> ColumnElement[bool]:
    """GiST-indexed spatial containment check (polygon contains WGS84 point)."""
    return geo_func.ST_Contains(polygon_col, point_4326(lon, lat))


def geography_distance_m(
    geom_a: ColumnElement[Any],
    geom_b: ColumnElement[Any],
) -> ColumnElement[float]:
    """Spheroidal WGS84 distance in meters via PostGIS geography cast."""
    return cast(
        geo_func.ST_Distance(cast(geom_a, Geography), cast(geom_b, Geography)),
        Float,
    )


def within_distance_m(
    geom_col: ColumnElement[Any],
    target_geom: ColumnElement[Any],
    radius_m: float,
) -> ColumnElement[bool]:
    """Index-friendly proximity search in meters using ST_DWithin on geography."""
    if radius_m < 0 or not math.isfinite(radius_m):
        raise ValueError("radius_m must be a non-negative finite number.")
    return geo_func.ST_DWithin(
        cast(geom_col, Geography),
        cast(target_geom, Geography),
        float(radius_m),
    )


def knn_distance_order(
    geom_col: ColumnElement[Any],
    lon: float,
    lat: float,
) -> ColumnElement[Any]:
    """PostGIS GiST KNN <-> ordering operator for nearest-neighbor queries."""
    return geom_col.op("<->")(point_4326(lon, lat))


def geodesic_area_km2_expr(geom_col: ColumnElement[Any]) -> ColumnElement[float]:
    """Accurate WGS84 geodesic area in square kilometers."""
    return cast(geo_func.ST_Area(cast(geom_col, Geography)), Float) / 1_000_000.0


def geodesic_length_m_expr(geom_col: ColumnElement[Any]) -> ColumnElement[float]:
    """Accurate WGS84 geodesic length in meters."""
    return cast(geo_func.ST_Length(cast(geom_col, Geography)), Float)


def geojson_expr(
    geom_col: ColumnElement[Any],
    simplify_tolerance: Optional[float] = None,
) -> ColumnElement[str]:
    """Serialize PostGIS geometry to RFC 7946 GeoJSON string, optionally simplified."""
    if simplify_tolerance is not None and simplify_tolerance > 0:
        return geo_func.ST_AsGeoJSON(
            geo_func.ST_SimplifyPreserveTopology(geom_col, float(simplify_tolerance))
        )
    return geo_func.ST_AsGeoJSON(geom_col)


def intersects_flood_exists(
    target_geom_col: ColumnElement[Any],
    flood_polygon_model: Any,
    incident_id: str,
) -> ColumnElement[bool]:
    """
    Correlated EXISTS predicate intersecting a feature geometry against non-validation
    flood polygons for an incident. Enables PostgreSQL GiST spatial index scan.
    """
    return exists(
        select(1).where(
            flood_polygon_model.incident_id == incident_id,
            flood_polygon_model.data_role != "validation_reference",
            geo_func.ST_Intersects(flood_polygon_model.geom, target_geom_col),
        )
    )
