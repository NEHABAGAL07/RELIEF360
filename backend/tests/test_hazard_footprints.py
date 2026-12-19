from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

from geoalchemy2.shape import from_shape
from shapely.geometry import MultiPolygon, Polygon

from app.services.incidents.feature_detail import get_feature_detail
from app.services.incidents.geojson_layers import get_layer_geojson
from app.services.incidents.hazard_footprints import (
    build_affected_area_feature,
    build_historical_footprint_geometry,
    compute_geodesic_area_km2,
    should_upgrade_legacy_bbox_geometry,
)


def _mock_wayanad_incident() -> SimpleNamespace:
    poly = build_historical_footprint_geometry("inc_hist_wayanad_2024", [76.08, 11.42, 76.26, 11.58])
    return SimpleNamespace(
        id="inc_hist_wayanad_2024",
        name="Wayanad Mundakkai–Chooralmala Landslides (July 2024)",
        hazard_type="landslide",
        mode="historical",
        status="archived",
        severity="critical",
        is_demo=False,
        data_role="historical_reference",
        analysis_status="reference_archived",
        confidence=0.92,
        limitations="Official historical reference boundary; verify field structures separately.",
        state="Kerala",
        district="Wayanad",
        place_names=["Mundakkai", "Chooralmala", "Meppadi"],
        start_date=datetime(2024, 7, 30, tzinfo=timezone.utc),
        updated_at=datetime(2024, 7, 30, tzinfo=timezone.utc),
        affected_area_geom=from_shape(MultiPolygon([poly]), srid=4326),
        sources=[
            SimpleNamespace(
                source_organization="NRSC / ISRO & NDMA",
                external_ref="NRSC-WAYANAD-2024",
            )
        ],
    )


def test_wayanad_footprint_is_elongated_irregular_and_upgrades_legacy_bbox():
    legacy_bbox = Polygon([
        (76.08, 11.42),
        (76.26, 11.42),
        (76.26, 11.58),
        (76.08, 11.58),
        (76.08, 11.42),
    ])
    assert should_upgrade_legacy_bbox_geometry("inc_hist_wayanad_2024", legacy_bbox) is True

    poly = build_historical_footprint_geometry("inc_hist_wayanad_2024", [76.08, 11.42, 76.26, 11.58])
    assert poly.is_valid
    assert len(poly.exterior.coords) > 20
    assert should_upgrade_legacy_bbox_geometry("inc_hist_wayanad_2024", poly) is False

    area_km2 = compute_geodesic_area_km2(poly)
    assert area_km2 is not None and 0.5 < area_km2 < 10.0


def test_affected_area_feature_distinguishes_reference_trace_vs_bbox_estimate():
    inc = _mock_wayanad_incident()
    db = MagicMock()
    db.get.return_value = inc

    layer = get_layer_geojson(db, "inc_hist_wayanad_2024", "affected_area")
    assert layer is not None
    assert len(layer.features) == 1
    feat = layer.features[0]
    props = feat["properties"]
    assert props["hazard_type"] == "landslide"
    assert props["is_estimated_boundary"] is False
    assert props["boundary_precision"] == "historical_reference_trace"
    assert props["annotations"]["crown"]["label"] == "CROWN"
    assert props["annotations"]["toe"]["label"] == "TOE"
    assert len(props["annotations"]["flow_path"]) >= 4

    # Feature detail click inspection works for incident_boundary
    detail = get_feature_detail(db, "inc_hist_wayanad_2024", "incident_boundary", "inc_hist_wayanad_2024")
    assert detail is not None
    assert detail.feature_type == "incident_boundary"
    assert detail.properties["hazard_type"] == "landslide"
    assert detail.properties["area_km2"] is not None

    # Generic incident with an axis-aligned bbox never fabricates CROWN/TOE annotations
    generic_inc = SimpleNamespace(
        id="inc_custom_flood",
        name="Custom Flood AOI",
        hazard_type="flood",
        mode="active",
        status="monitoring",
        severity="high",
        is_demo=False,
        data_role="user_reported",
        analysis_status="pending",
        confidence=None,
        limitations=None,
        state="Assam",
        district="Morigaon",
        start_date=datetime(2024, 8, 1, tzinfo=timezone.utc),
        updated_at=datetime(2024, 8, 1, tzinfo=timezone.utc),
        sources=[],
    )
    bbox_gj = {
        "type": "Polygon",
        "coordinates": [[[92.1, 26.1], [92.3, 26.1], [92.3, 26.3], [92.1, 26.3], [92.1, 26.1]]],
    }
    generic_feat = build_affected_area_feature(generic_inc, bbox_gj)
    assert generic_feat is not None
    assert generic_feat["properties"]["is_estimated_boundary"] is True
    assert generic_feat["properties"]["boundary_precision"] == "bounding_box_approximation"
    assert generic_feat["properties"]["annotations"] is None
