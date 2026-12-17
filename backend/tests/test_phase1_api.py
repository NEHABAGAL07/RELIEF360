from datetime import datetime, timezone
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient
from shapely.geometry import Polygon

from app.core.database import get_db
from app.main import app
from app.schemas.incident import (
    FeatureDetailOut,
    GeoJSONFeatureCollection,
    IncidentListResponse,
    IncidentOut,
    IncidentSummaryStats,
)
from app.services.geometry_utils import compute_geodesic_area_km2, parse_bbox_param


def test_geometry_geodesic_area_and_bbox():
    # ~1km x 1km square near Guwahati (~26.2N, 92.1E)
    poly = Polygon([
        (92.10, 26.20),
        (92.11, 26.20),
        (92.11, 26.21),
        (92.10, 26.21),
        (92.10, 26.20),
    ])
    area = compute_geodesic_area_km2(poly)
    assert 0.9 <= area <= 1.3

    bbox = parse_bbox_param("91.5,26.0,92.5,26.5")
    assert bbox == (91.5, 26.0, 92.5, 26.5)


def test_health_endpoint_handles_db_status():
    with patch("app.api.health.check_database_status") as mock_status:
        mock_status.return_value = {
            "connected": True,
            "postgis": True,
            "postgis_version": "3.4",
            "pgvector": True,
            "error": None,
        }
        client = TestClient(app)
        resp = client.get("/api/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert data["database"]["postgis"] is True
        assert "providers" in data


def test_map_config_has_attribution_and_no_secrets():
    client = TestClient(app)
    resp = client.get("/api/map/config")
    assert resp.status_code == 200
    data = resp.json()
    assert data["default_basemap"] in {"osm_dark", "esri_world_imagery", "osm_standard", "custom_xyz"}
    assert len(data["basemaps"]) >= 3
    for bm in data["basemaps"]:
        assert bm["attribution"]
        assert bm["tiles"]
        assert all("carto" not in tile.lower() for tile in bm["tiles"])


def test_incidents_and_feature_detail_endpoints():
    now = datetime(2024, 7, 15, 6, 0, tzinfo=timezone.utc)
    demo_inc = IncidentOut(
        id="inc_demo_assam_2024",
        name="Assam Brahmaputra Flood Corridor — Mayong & Morigaon (DEMO)",
        hazard_type="flood",
        mode="demo",
        status="active",
        start_date=now,
        end_date=None,
        date_precision="day",
        country="India",
        state="Assam",
        district="Morigaon",
        place_names=["Mayong"],
        centroid=[92.125, 26.205],
        bbox=[92.02, 26.135, 92.225, 26.265],
        description="DEMO",
        severity="high",
        is_demo=True,
        data_role="demo",
        analysis_status="completed",
        version=1,
        created_at=now,
        updated_at=now,
        sources=[],
    )

    def _override_db():
        yield MagicMock()

    app.dependency_overrides[get_db] = _override_db
    try:
        client = TestClient(app)
        with patch("app.services.incident_service.list_incidents") as mock_list:
            mock_list.return_value = IncidentListResponse(items=[demo_inc], total=1, page=1, page_size=20)
            r = client.get("/api/incidents?mode=demo")
            assert r.status_code == 200
            assert r.json()["items"][0]["is_demo"] is True

        with patch("app.services.incident_service.get_incident_summary_stats") as mock_sum:
            mock_sum.return_value = IncidentSummaryStats(
                incident_id="inc_demo_assam_2024",
                is_demo=True,
                data_role="demo",
                analysis_status="completed",
                flood_area_km2=18.4,
                flood_status="completed",
                population_exposed=None,
                population_status="unavailable",
            )
            r = client.get("/api/incidents/inc_demo_assam_2024/summary")
            assert r.status_code == 200
            assert r.json()["population_exposed"] is None
            assert r.json()["population_status"] == "unavailable"

        with patch("app.services.incident_service.get_layer_geojson") as mock_layer:
            mock_layer.return_value = GeoJSONFeatureCollection(
                layer="flood",
                incident_id="inc_demo_assam_2024",
                is_demo=True,
                data_role="demo",
                status="available",
                source_attribution="DEMO Synthetic Flood Mask",
                features=[],
            )
            r = client.get("/api/incidents/inc_demo_assam_2024/layers/flood")
            assert r.status_code == 200
            assert r.json()["is_demo"] is True

        with patch("app.services.incident_service.get_feature_detail") as mock_feat:
            mock_feat.return_value = FeatureDetailOut(
                id="inf_demo_br_2",
                feature_type="bridge",
                incident_id="inc_demo_assam_2024",
                name="Raja Char Causeway Bridge",
                properties={"operational_status": "blocked"},
                source_data="DEMO",
                data_role="demo",
                is_demo=True,
            )
            r = client.get("/api/incidents/inc_demo_assam_2024/features/bridge/inf_demo_br_2")
            assert r.status_code == 200
            assert r.json()["name"] == "Raja Char Causeway Bridge"
    finally:
        app.dependency_overrides.clear()
