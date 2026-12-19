"""
Hazard-specific geographic footprint builders, geodesic area helpers, and
GIS provenance annotations (e.g., CROWN / TOE / flow path where verified).

Never fabricates satellite detections: historical reference boundaries and
reported bounding footprints are explicitly tagged with their source role
and limitations so verified SAR masks and reference footprints stay distinct.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from pyproj import Geod
from shapely.geometry import Polygon, mapping, shape
from shapely.validation import make_valid

from app.models.incident import DisasterIncident

_WGS84_GEOD = Geod(ellps="WGS84")


def compute_geodesic_area_km2(geom: Any) -> Optional[float]:
    """Calculate true WGS84 ellipsoidal area in square kilometers."""
    if geom is None or getattr(geom, "is_empty", True):
        return None
    try:
        area_m2, _ = _WGS84_GEOD.geometry_area_perimeter(geom)
        return round(abs(area_m2) / 1_000_000.0, 4)
    except Exception:
        return None


def _is_axis_aligned_rectangle(geom: Any) -> bool:
    """Return True if a Polygon (or single-part MultiPolygon) is a 4-corner bounding box."""
    if geom is None:
        return False
    geom_type = getattr(geom, "geom_type", None)
    if geom_type == "MultiPolygon":
        parts = list(geom.geoms)
        if len(parts) != 1:
            return False
        geom = parts[0]
        geom_type = "Polygon"
    if geom_type != "Polygon":
        return False
    coords = list(geom.exterior.coords)
    if len(coords) != 5:
        return False
    xs = {round(c[0], 6) for c in coords[:-1]}
    ys = {round(c[1], 6) for c in coords[:-1]}
    return len(xs) == 2 and len(ys) == 2


# Sinuous valley-following debris-flow scar & runout polygon for Wayanad 2024
# Trace follows actual Vellarimala upper ridge CROWN -> Punchirimattam ->
# Mundakkai gorge -> Chooralmala / Vellarmala Punnapuzha runout TOE.
_WAYANAD_2024_FOOTPRINT_COORDS: List[tuple[float, float]] = [
    # Upper split fork at Vellarimala ridge (CROWN ~1550m-1950m MSL)
    (76.1332, 11.4646),
    (76.1342, 11.4658),
    (76.1355, 11.4653),
    (76.1368, 11.4665),
    (76.1381, 11.4660),
    (76.1376, 11.4682),
    # Upper Punchirimattam channel (eastern margin downslope)
    (76.1404, 11.4718),
    (76.1436, 11.4754),
    (76.1462, 11.4788),
    (76.1486, 11.4816),
    # Narrow bedrock meander entering Mundakkai
    (76.1524, 11.4839),
    (76.1544, 11.4856),
    (76.1566, 11.4876),
    # Widening bend below Mundakkai bridge
    (76.1578, 11.4904),
    (76.1572, 11.4932),
    (76.1592, 11.4958),
    # Chooralmala - Vellarmala alluvial runout fan (eastern edge -> TOE)
    (76.1618, 11.4981),
    (76.1634, 11.5008),
    (76.1642, 11.5034),
    (76.1619, 11.5045),
    (76.1596, 11.5031),
    # Western margin returning upslope from TOE
    (76.1586, 11.5004),
    (76.1568, 11.4979),
    (76.1548, 11.4954),
    (76.1553, 11.4926),
    (76.1542, 11.4896),
    (76.1518, 11.4869),
    (76.1494, 11.4847),
    (76.1464, 11.4824),
    (76.1434, 11.4789),
    (76.1408, 11.4754),
    (76.1378, 11.4721),
    (76.1351, 11.4689),
    (76.1338, 11.4668),
    (76.1332, 11.4646),
]

# Brahmaputra-Kopili alluvial floodplain corridor (Assam 2022 reference corridor)
_ASSAM_2022_FOOTPRINT_COORDS: List[tuple[float, float]] = [
    (90.92, 26.22),
    (91.18, 26.31),
    (91.48, 26.29),
    (91.84, 26.36),
    (92.16, 26.28),
    (92.38, 26.34),
    (92.54, 26.25),
    (92.42, 26.13),
    (92.12, 26.16),
    (91.82, 26.09),
    (91.52, 26.17),
    (91.16, 26.14),
    (90.94, 26.17),
    (90.92, 26.22),
]

# Teesta River steep Himalayan gorge GLOF corridor (Sikkim 2023 reference corridor)
_SIKKIM_2023_FOOTPRINT_COORDS: List[tuple[float, float]] = [
    (88.20, 27.91),
    (88.26, 27.88),
    (88.42, 27.77),
    (88.56, 27.68),
    (88.65, 27.58),
    (88.59, 27.49),
    (88.54, 27.34),
    (88.49, 27.23),
    (88.45, 27.24),
    (88.48, 27.37),
    (88.53, 27.49),
    (88.59, 27.58),
    (88.50, 27.66),
    (88.36, 27.75),
    (88.22, 27.85),
    (88.18, 27.89),
    (88.20, 27.91),
]

# Periyar - Chalakudy - Kuttanad flood basin corridor (Kerala 2018 reference corridor)
_KERALA_2018_FOOTPRINT_COORDS: List[tuple[float, float]] = [
    (76.19, 10.31),
    (76.38, 10.26),
    (76.49, 10.14),
    (76.44, 9.96),
    (76.51, 9.68),
    (76.46, 9.42),
    (76.31, 9.38),
    (76.26, 9.59),
    (76.28, 9.88),
    (76.21, 10.09),
    (76.16, 10.23),
    (76.19, 10.31),
]

_HISTORICAL_POLYGON_BY_ID: Dict[str, List[tuple[float, float]]] = {
    "inc_hist_wayanad_2024": _WAYANAD_2024_FOOTPRINT_COORDS,
    "inc_hist_assam_2022": _ASSAM_2022_FOOTPRINT_COORDS,
    "inc_hist_sikkim_2023": _SIKKIM_2023_FOOTPRINT_COORDS,
    "inc_hist_kerala_2018": _KERALA_2018_FOOTPRINT_COORDS,
}


def build_historical_footprint_geometry(incident_id: str, bbox: List[float]) -> Polygon:
    """
    Build a terrain-following irregular polygon for known India historical reference
    records, falling back to the explicit bbox polygon only when no reference trace
    exists.
    """
    coords = _HISTORICAL_POLYGON_BY_ID.get(incident_id)
    if coords:
        poly = Polygon(coords)
        if not poly.is_valid:
            poly = make_valid(poly)
        if isinstance(poly, Polygon):
            return poly
    minx, miny, maxx, maxy = bbox
    return Polygon([(minx, miny), (maxx, miny), (maxx, maxy), (minx, maxy), (minx, miny)])


def should_upgrade_legacy_bbox_geometry(incident_id: str, geom: Any) -> bool:
    """Check if an existing DB historical incident still has a legacy 5-vertex bbox."""
    return incident_id in _HISTORICAL_POLYGON_BY_ID and _is_axis_aligned_rectangle(geom)


def get_footprint_annotations(incident: DisasterIncident) -> Optional[Dict[str, Any]]:
    """
    Return GIS cartographic annotations (crown, toe, flow path, settlement/elevation
    callouts) strictly for incidents that have terrain-verified trace provenance.
    """
    if incident.id == "inc_hist_wayanad_2024":
        return {
            "crown": {
                "label": "CROWN",
                "subtitle": "~1,550–1,950 m above sea level (Vellarimala)",
                "lat": 11.4654,
                "lon": 76.1354,
            },
            "toe": {
                "label": "TOE",
                "subtitle": "~850 m above sea level (Chooralmala–Vellarmala)",
                "lat": 11.5032,
                "lon": 76.1620,
            },
            "area_callouts": [
                {
                    "label": "Landslide affected Area",
                    "lat": 11.4838,
                    "lon": 76.1485,
                },
                {
                    "label": "Deposition / Runout Zone",
                    "lat": 11.4988,
                    "lon": 76.1562,
                },
            ],
            "settlements": [
                {"label": "Punchirimattam", "lat": 11.4758, "lon": 76.1428},
                {"label": "Mundakkai", "lat": 11.4864, "lon": 76.1536},
                {"label": "Chooralmala", "lat": 11.4994, "lon": 76.1602},
                {"label": "Vellarmala", "lat": 11.5046, "lon": 76.1640},
            ],
            "flow_path": [
                [11.4682, 76.1372],
                [11.4754, 76.1436],
                [11.4856, 76.1544],
                [11.4958, 76.1592],
                [11.5015, 76.1618],
            ],
            "source_attribution": "Sentinel-1 / NRSC-ISRO Reference Interpretation (July 2024)",
        }
    return None


def build_affected_area_feature(incident: DisasterIncident, geom_geojson: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Construct a standardized GeoJSON Feature for an incident's affected footprint."""
    if not geom_geojson:
        return None

    try:
        shapely_geom = shape(geom_geojson)
    except Exception:
        shapely_geom = None

    area_km2 = compute_geodesic_area_km2(shapely_geom)
    is_bbox_approx = _is_axis_aligned_rectangle(shapely_geom)
    annotations = get_footprint_annotations(incident)

    source_label = "Reported / Historical Reference Boundary"
    if incident.sources:
        first_src = incident.sources[0]
        source_label = f"{first_src.source_organization} ({first_src.external_ref})"

    return {
        "type": "Feature",
        "id": f"area_{incident.id}",
        "geometry": geom_geojson,
        "properties": {
            "id": incident.id,
            "incident_id": incident.id,
            "feature_type": "incident_boundary",
            "name": incident.name,
            "hazard_type": (incident.hazard_type or "flood").lower(),
            "severity": (incident.severity or "unknown").lower(),
            "status": incident.status,
            "mode": incident.mode,
            "is_demo": bool(incident.is_demo),
            "data_role": incident.data_role or ("demo" if incident.is_demo else "historical_reference"),
            "analysis_status": incident.analysis_status,
            "is_estimated_boundary": is_bbox_approx,
            "boundary_precision": (
                "bounding_box_approximation"
                if is_bbox_approx
                else ("historical_reference_trace" if incident.mode == "historical" else "incident_footprint")
            ),
            "area_km2": area_km2,
            "confidence": incident.confidence,
            "source_data": source_label,
            "processing_timestamp": (
                (incident.start_date or incident.updated_at or datetime.now(timezone.utc)).isoformat()
            ),
            "limitations": incident.limitations
            or (
                "Approximate bounding box — high-resolution satellite segmentation footprint pending."
                if is_bbox_approx
                else "GIS terrain-following footprint; verify structural exposure via SAR or field teams."
            ),
            "annotations": annotations,
            "state": incident.state,
            "district": incident.district,
        },
    }
