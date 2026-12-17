from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from geoalchemy2.shape import from_shape
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_bounds
from shapely.geometry import LineString, Point, Polygon
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

import app.core.database as db_module
from app.core.config import get_settings
from app.main import app
from app.models.geospatial import InfrastructureAsset, RoadSegment, Settlement
from app.models.incident import DisasterIncident
from app.services.connectivity_service import analyze_connectivity_in_memory
from app.services.infrastructure_service import parse_overpass_payload
from app.services.route_service import compute_routes_between_points


def _write_test_geotiff(path: Path, array: np.ndarray, bounds=(92.0, 26.0, 92.1, 26.1), crs="EPSG:4326"):
    h, w = array.shape
    transform = from_bounds(*bounds, width=w, height=h)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=h,
        width=w,
        count=1,
        dtype=array.dtype,
        crs=crs,
        transform=transform,
        nodata=-9999.0,
    ) as dst:
        dst.write(array, 1)


def test_expanded_osm_parser_extracts_schools_government_and_critical_infra():
    sample = {
        "elements": [
            {"type": "node", "id": 10, "lat": 26.20, "lon": 92.10, "tags": {"amenity": "school", "name": "Morigaon High"}},
            {"type": "node", "id": 11, "lat": 26.21, "lon": 92.11, "tags": {"office": "government", "name": "DC Office"}},
            {"type": "node", "id": 12, "lat": 26.22, "lon": 92.12, "tags": {"power": "substation", "name": "Grid Sub"}},
        ]
    }
    parsed = parse_overpass_payload(sample)
    types = sorted(a["asset_type"] for a in parsed["assets"])
    assert types == ["critical_infra", "government", "school"]


def test_flood_aware_routing_prefers_dry_corridor_and_reports_baseline_delta():
    n_a = (92.10, 26.10)
    n_b = (92.12, 26.10)
    n_c = (92.11, 26.12)

    # Direct flooded segment A->B (3 km @ 60 km/h = 3 min * 3.0 penalty = 9 min)
    # Dry detour A->C->B (2 km + 2 km @ 60 km/h = 4 min)
    roads = [
        RoadSegment(
            id="rd_flooded",
            incident_id="inc_t",
            name="Flooded Direct",
            highway_type="secondary",
            geom=from_shape(LineString([n_a, n_b]), srid=4326),
            u_node="a",
            v_node="b",
            length_m=3000.0,
            max_speed_kmh=60.0,
            flood_exposed=True,
            operational_status="open",
        ),
        RoadSegment(
            id="rd_dry1",
            incident_id="inc_t",
            name="Dry North 1",
            highway_type="primary",
            geom=from_shape(LineString([n_a, n_c]), srid=4326),
            u_node="a",
            v_node="c",
            length_m=2000.0,
            max_speed_kmh=60.0,
            flood_exposed=False,
            operational_status="open",
        ),
        RoadSegment(
            id="rd_dry2",
            incident_id="inc_t",
            name="Dry North 2",
            highway_type="primary",
            geom=from_shape(LineString([n_c, n_b]), srid=4326),
            u_node="c",
            v_node="b",
            length_m=2000.0,
            max_speed_kmh=60.0,
            flood_exposed=False,
            operational_status="open",
        ),
    ]
    res = compute_routes_between_points(roads, n_a, n_b)
    assert res["primary"]["status"] == "feasible"
    assert res["primary"]["flood_exposed_segments"] is False
    assert res["primary"]["distance_km"] == 4.0
    assert res["primary"]["geometry"]["type"] == "LineString"
    assert res["alternate"]["status"] == "feasible"
    assert res["alternate"]["distance_km"] == 3.0

    # Connectivity baseline vs disaster delta when flooded segment is blocked
    roads[0].operational_status = "blocked"
    settlements = [
        Settlement(id="s1", incident_id="inc_t", name="S1", geom=from_shape(Point(*n_a), srid=4326)),
        Settlement(id="s2", incident_id="inc_t", name="S2", geom=from_shape(Point(*n_b), srid=4326)),
    ]
    hospitals = [
        InfrastructureAsset(
            id="h1", incident_id="inc_t", asset_type="hospital", name="H1",
            geom=from_shape(Point(*n_a), srid=4326), operational_status="open",
        )
    ]
    conn = analyze_connectivity_in_memory(roads, settlements, hospitals)
    assert conn["baseline_comparison"]["blocked_road_segments"] == 1
    assert conn["baseline_comparison"]["lost_road_length_km"] == 3.0


def _real_db_available() -> bool:
    try:
        eng = create_engine(get_settings().normalized_database_url, connect_args={"connect_timeout": 2})
        with eng.connect() as conn:
            conn.execute(text("SELECT 1"))
        eng.dispose()
        return True
    except Exception:
        return False


@pytest.mark.skipif(not _real_db_available(), reason="PostgreSQL+PostGIS not available")
def test_end_to_end_postgis_workflow_sar_population_watch_copilot_reports_ws(tmp_path: Path, monkeypatch):
    real_engine = create_engine(get_settings().normalized_database_url, pool_pre_ping=True)
    RealSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=real_engine)
    orig_session_local = db_module.SessionLocal
    orig_overrides = dict(app.dependency_overrides)

    db_module.SessionLocal = RealSessionLocal
    app.dependency_overrides.clear()
    created_inc_id = None

    with TestClient(app) as client:
        # 1. Create incident + update severity + filter by district/severity
        inc_resp = client.post(
            "/api/incidents",
            json={
                "name": "Integration Test Flood Event",
                "hazard_type": "flood",
                "mode": "active",
                "status": "active",
                "state": "Assam",
                "district": "Dhemaji",
                "severity": "moderate",
                "lat": 26.05,
                "lon": 92.05,
                "affected_area_geojson": {
                    "type": "Polygon",
                    "coordinates": [[[92.0, 26.0], [92.1, 26.0], [92.1, 26.1], [92.0, 26.1], [92.0, 26.0]]],
                },
                "source_organization": "ASDMA Test",
            },
        )
        assert inc_resp.status_code == 201, inc_resp.text
        created_inc_id = inc_resp.json()["id"]

        try:
            patch_resp = client.patch(
                f"/api/incidents/{created_inc_id}",
                json={"severity": "high", "severity_evidence": "CWC danger level exceeded"},
            )
            assert patch_resp.status_code == 200
            assert patch_resp.json()["severity"] == "high"
            assert patch_resp.json()["version"] == 2

            filter_resp = client.get("/api/incidents?district=Dhemaji&severity=high")
            assert filter_resp.status_code == 200
            assert any(i["id"] == created_inc_id for i in filter_resp.json()["items"])

            # Invalid AOI rejected with 400
            bad_aoi = client.post(
                f"/api/incidents/{created_inc_id}/aois",
                json={"name": "Bad", "geometry": {"type": "Point", "coordinates": [92.0, 26.0]}},
            )
            assert bad_aoi.status_code == 400

            # 2. Satellite status & CDSE unavailable check (no fabricated flood polygons)
            sat_status = client.get("/api/satellite/status")
            assert sat_status.status_code == 200
            assert "download_authorized" in sat_status.json()

            unavail_an = client.post(
                f"/api/satellite/incidents/{created_inc_id}/analyze",
                json={"mode": "cdse_product", "scene_id": "S1A_TEST"},
            )
            assert unavail_an.status_code == 200
            assert unavail_an.json()["status"] == "unavailable"

            # 3. Real SAR GeoTIFF + Population GeoTIFF + DEM GeoTIFF processing
            post_sar = np.full((40, 40), -8.0, dtype=np.float32)
            post_sar[10:25, 10:25] = -21.0  # dark open water backscatter in dB
            pre_sar = np.full((40, 40), -7.5, dtype=np.float32)

            post_tif = tmp_path / "post_s1.tif"
            pre_tif = tmp_path / "pre_s1.tif"
            pop_tif = tmp_path / "worldpop_test.tif"
            dem_tif = tmp_path / "cop_dem_test.tif"

            _write_test_geotiff(post_tif, post_sar)
            _write_test_geotiff(pre_tif, pre_sar)
            _write_test_geotiff(pop_tif, np.full((40, 40), 10.0, dtype=np.float32))
            _write_test_geotiff(dem_tif, np.full((40, 40), 52.0, dtype=np.float32))

            monkeypatch.setenv("POPULATION_DATASET_PROVIDER", "worldpop_local")
            monkeypatch.setenv("POPULATION_RASTER_PATH", str(pop_tif))
            monkeypatch.setenv("DEM_RASTER_PATH", str(dem_tif))
            get_settings.cache_clear()

            sar_res = client.post(
                f"/api/satellite/incidents/{created_inc_id}/analyze",
                json={
                    "mode": "local_sar_geotiff",
                    "post_raster_path": str(post_tif),
                    "pre_raster_path": str(pre_tif),
                    "threshold_db": -15.0,
                    "delta_db": -3.0,
                    "acquisition_date": "2026-07-15T12:00:00Z",
                },
            )
            assert sar_res.status_code == 200, sar_res.text
            sar_data = sar_res.json()
            assert sar_data["status"] == "completed"
            assert sar_data["total_area_km2"] > 0
            assert sar_data["is_demo"] is False

            # Flood progression & population endpoint
            prog = client.get(f"/api/incidents/{created_inc_id}/flood/progression")
            assert prog.status_code == 200
            assert prog.json()["count"] >= 1

            pop_ep = client.get(f"/api/incidents/{created_inc_id}/impact/population")
            assert pop_ep.status_code == 200
            assert pop_ep.json()["status"] == "completed"
            assert pop_ep.json()["total_exposed"] > 0
            assert pop_ep.json()["spatial_resolution_m"] is not None

            # Validation run comparison (isolated table)
            val_resp = client.post(
                f"/api/satellite/incidents/{created_inc_id}/validation",
                json={
                    "reference_product_name": "EMSR_TEST_REF",
                    "reference_geojson": {
                        "type": "Polygon",
                        "coordinates": [[[92.025, 26.035], [92.065, 26.035], [92.065, 26.075], [92.025, 26.075], [92.025, 26.035]]],
                    },
                },
            )
            assert val_resp.status_code == 200, val_resp.text
            assert 0.0 < val_resp.json()["iou"] <= 1.0

            # 4. Preparedness DEM vulnerability
            vuln_resp = client.post(f"/api/incidents/{created_inc_id}/vulnerability/compute")
            assert vuln_resp.status_code == 200, vuln_resp.text
            assert vuln_resp.json()["status"] == "completed"
            assert vuln_resp.json()["assessment"]["mean_elevation_m"] == 52.0

            # 5. Teams, Missions, Resources, Field Reports + PATCH updates
            team_r = client.post(
                f"/api/incidents/{created_inc_id}/teams",
                json={"name": "NDRF Test Alpha", "team_type": "Boats", "capacity": 10, "lat": 26.02, "lon": 92.02},
            )
            assert team_r.status_code == 201
            team_id = team_r.json()["id"]

            team_p = client.patch(
                f"/api/incidents/{created_inc_id}/teams/{team_id}",
                json={"status": "deployed", "lat": 26.04, "lon": 92.04},
            )
            assert team_p.status_code == 200
            assert team_p.json()["status"] == "deployed"

            msn_r = client.post(
                f"/api/incidents/{created_inc_id}/missions",
                json={"title": "Test Boat Evac", "assigned_team_id": team_id, "priority_level": "critical"},
            )
            assert msn_r.status_code == 201
            msn_id = msn_r.json()["id"]

            msn_p = client.patch(
                f"/api/incidents/{created_inc_id}/missions/{msn_id}",
                json={"status": "active"},
            )
            assert msn_p.status_code == 200
            assert msn_p.json()["status"] == "active"

            res_add = client.post(
                f"/api/incidents/{created_inc_id}/resources",
                json={"resource_type": "Inflatable Rescue Boats", "unit": "boats", "available_quantity": 5, "location_name": "Dhemaji Hub"},
            )
            assert res_add.status_code == 201
            res_id = res_add.json()["id"]

            res_alloc = client.post(
                f"/api/incidents/{created_inc_id}/resources/allocate",
                json={"resource_id": res_id, "quantity": 2},
            )
            assert res_alloc.status_code == 200
            assert res_alloc.json()["remaining_quantity"] == 3

            fr_r = client.post(
                f"/api/incidents/{created_inc_id}/field-reports",
                json={
                    "reporter_name": "Team Alpha",
                    "report_type": "road_blocked",
                    "summary": "Approach road submerged 1m.",
                    "lat": 26.04,
                    "lon": 92.04,
                },
            )
            assert fr_r.status_code == 201
            fr_id = fr_r.json()["field_report_id"]

            fr_p = client.patch(
                f"/api/incidents/{created_inc_id}/field-reports/{fr_id}",
                json={"verification_status": "resolved"},
            )
            assert fr_p.status_code == 200
            assert fr_p.json()["verification_status"] == "resolved"

            # 6. Command Center Overview + Situation Report JSON & PDF
            cc = client.get("/api/command-center/overview")
            assert cc.status_code == 200
            assert "kpis" in cc.json()
            assert "severity_breakdown" in cc.json()

            rpt = client.post(f"/api/incidents/{created_inc_id}/reports/generate")
            assert rpt.status_code == 201
            rpt_id = rpt.json()["id"]

            rev = client.post(
                f"/api/incidents/{created_inc_id}/reports/{rpt_id}/review",
                json={"reviewed_by": "District Collector"},
            )
            assert rev.status_code == 200
            assert rev.json()["report_status"] == "REVIEWED"

            pdf = client.get(f"/api/incidents/{created_inc_id}/reports/{rpt_id}/pdf")
            assert pdf.status_code == 200
            assert pdf.content[:4] == b"%PDF"

            # 7. Disaster Watch (mocked USGS feed) & Copilot (deterministic grounded)
            with patch(
                "app.providers.disaster_watch.fetch_usgs_earthquakes",
                new=AsyncMock(
                    return_value={
                        "status": "ok",
                        "alerts": [
                            {
                                "external_id": "usgs_test_dhemaji_1",
                                "headline": "M4.8 Earthquake — Dhemaji, Assam",
                                "hazard_category": "earthquake",
                                "severity": "moderate",
                                "region_text": "Assam, India",
                                "issuer": "USGS Earthquake Hazards Program",
                                "source_url": "https://earthquake.usgs.gov/",
                                "issued_at": datetime.now(timezone.utc),
                                "lat": 27.4,
                                "lon": 94.5,
                                "description": "Test seismic event",
                                "raw_payload": {"mag": 4.8},
                            }
                        ],
                    }
                ),
            ):
                sync_r = client.post("/api/watch/sync?provider=usgs")
                assert sync_r.status_code == 200
                assert sync_r.json()["providers"][0]["status"] == "ok"

            sources_r = client.get("/api/watch/sources")
            assert sources_r.status_code == 200
            assert len(sources_r.json()["sources"]) == 5

            cop_r = client.post(
                "/api/copilot/query",
                json={"question": "Summarize the current disaster exposure and population.", "incident_id": created_inc_id},
            )
            assert cop_r.status_code == 200
            assert cop_r.json()["status"] == "ok"
            assert cop_r.json()["mode"] == "grounded_deterministic"
            assert len(cop_r.json()["sources"]) > 0

            # 8. WebSocket live ping/pong
            with client.websocket_connect(f"/api/ws/incidents/{created_inc_id}") as ws:
                ws.send_text("ping")
                msg = ws.receive_text()
                assert "pong" in msg

            # 9. Terrain proxy returns 404 when TERRAIN_TILE_URL is unset
            terr = client.get("/api/map/terrain/1/1/1")
            assert terr.status_code == 404

        finally:
            get_settings.cache_clear()
            if created_inc_id:
                with RealSessionLocal() as db:
                    db.execute(
                        text("DELETE FROM official_alerts WHERE external_id = 'usgs_test_dhemaji_1'")
                    )
                    db.execute(
                        text("DELETE FROM audit_logs WHERE incident_id = :iid"),
                        {"iid": created_inc_id},
                    )
                    db.execute(
                        text("DELETE FROM app_notifications WHERE incident_id = :iid"),
                        {"iid": created_inc_id},
                    )
                    inc = db.get(DisasterIncident, created_inc_id)
                    if inc:
                        db.delete(inc)
                    db.commit()
            real_engine.dispose()
            db_module.SessionLocal = orig_session_local
            app.dependency_overrides.clear()
            app.dependency_overrides.update(orig_overrides)


def test_security_auth_required_enforces_roles(monkeypatch):
    orig_overrides = dict(app.dependency_overrides)
    app.dependency_overrides.clear()
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("OPERATOR_API_TOKEN", "op-secret-123")
    monkeypatch.setenv("FIELD_TEAM_API_TOKEN", "ft-secret-456")
    get_settings.cache_clear()
    try:
        client = TestClient(app)
        # Missing token -> 401
        r1 = client.post("/api/incidents", json={"name": "NoAuth"})
        assert r1.status_code == 401

        # Field team cannot create incidents -> 403
        r2 = client.post(
            "/api/incidents",
            json={"name": "FieldAttempt"},
            headers={"Authorization": "Bearer ft-secret-456"},
        )
        assert r2.status_code == 403

        # Wrong token -> 403
        r3 = client.post(
            "/api/incidents",
            json={"name": "WrongToken"},
            headers={"Authorization": "Bearer bad-token"},
        )
        assert r3.status_code == 403
    finally:
        get_settings.cache_clear()
        app.dependency_overrides.clear()
        app.dependency_overrides.update(orig_overrides)
