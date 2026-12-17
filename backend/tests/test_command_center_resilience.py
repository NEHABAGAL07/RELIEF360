from datetime import datetime, timezone
from fastapi.testclient import TestClient
from geoalchemy2.elements import WKTElement
from shapely.geometry import Point
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import engine, get_db
from app.main import app
from app.models.incident import DisasterIncident
from app.services.geometry_utils import (
    geom_to_bbox,
    geom_to_centroid_lonlat,
    geom_to_geojson,
    simplify_geom_geojson,
)


def _with_isolated_tx():
    conn = engine.connect()
    outer_tx = conn.begin()
    db = Session(bind=conn, join_transaction_mode="create_savepoint")
    return conn, outer_tx, db


def test_empty_database_command_center_and_incidents_return_200():
    conn, outer_tx, db = _with_isolated_tx()
    app.dependency_overrides[get_db] = lambda: db
    try:
        for tbl in (
            "audit_logs",
            "app_notifications",
            "official_alerts",
            "news_items",
            "vulnerability_assessments",
            "disaster_incidents",
        ):
            db.execute(text(f"DELETE FROM {tbl}"))
        db.flush()

        client = TestClient(app)

        assert client.get("/api/health").status_code == 200
        assert client.get("/api/map/config").status_code == 200

        inc_res = client.get("/api/incidents")
        assert inc_res.status_code == 200
        assert inc_res.json()["items"] == []
        assert inc_res.json()["total"] == 0

        ov_res = client.get("/api/command-center/overview")
        assert ov_res.status_code == 200
        ov = ov_res.json()
        assert len(ov["kpis"]) == 6
        active_card = next(k for k in ov["kpis"] if k["id"] == "active_disasters")
        assert active_card["value"] == 0
        pop_card = next(k for k in ov["kpis"] if k["id"] == "people_affected")
        assert pop_card["display_value"] == "N/A"

        intel_res = client.get("/api/command-center/intelligence")
        assert intel_res.status_code == 200
        assert intel_res.json()["total_items"] == 0
        assert intel_res.json()["items"] == []

        layers_res = client.get("/api/command-center/map-layers")
        assert layers_res.status_code == 200
        assert layers_res.json()["layers"]["active_disasters"]["features"] == []

        assert client.get("/api/command-center/activity").status_code == 200
        assert client.get("/api/command-center/operations-status").status_code == 200
        assert client.get("/api/command-center/situation-report").status_code == 200
    finally:
        app.dependency_overrides.clear()
        db.close()
        outer_tx.rollback()
        conn.close()


def test_incomplete_incident_and_include_demo_filter():
    conn, outer_tx, db = _with_isolated_tx()
    app.dependency_overrides[get_db] = lambda: db
    try:
        db.execute(text("DELETE FROM disaster_incidents"))
        db.flush()

        # Real incident with NO geometry, NO severity, NO state/district
        real_inc = DisasterIncident(
            id="inc_real_minimal",
            name="Minimal Real Landslide",
            hazard_type="landslide",
            mode="active",
            status="monitoring",
            severity=None,
            is_demo=False,
            data_role="official_reported",
            analysis_status="not_started",
            centroid_geom=None,
            affected_area_geom=None,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        demo_inc = DisasterIncident(
            id="inc_demo_only",
            name="Demo Cyclone Drill",
            hazard_type="cyclone",
            mode="demo",
            status="active",
            severity="high",
            is_demo=True,
            data_role="demo",
            analysis_status="not_started",
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        db.add_all([real_inc, demo_inc])
        db.flush()

        client = TestClient(app)

        # include_demo=true returns both
        both = client.get("/api/incidents?include_demo=true")
        assert both.status_code == 200
        assert {i["id"] for i in both.json()["items"]} == {"inc_real_minimal", "inc_demo_only"}

        # include_demo=false excludes demo
        real_only = client.get("/api/incidents?include_demo=false")
        assert real_only.status_code == 200
        assert [i["id"] for i in real_only.json()["items"]] == ["inc_real_minimal"]

        # Overview & Intelligence handle incomplete null-geometry incident safely
        ov_real = client.get("/api/command-center/overview?include_demo=false")
        assert ov_real.status_code == 200
        assert ov_real.json()["data_scope"]["active_count"] == 1
        assert ov_real.json()["data_scope"]["has_demo_data"] is False

        intel_real = client.get("/api/command-center/intelligence?include_demo=false")
        assert intel_real.status_code == 200
        assert any(it["incident_id"] == "inc_real_minimal" for it in intel_real.json()["items"])

        layers_real = client.get("/api/command-center/map-layers?include_demo=false")
        assert layers_real.status_code == 200

        # Create a brand new real incident via POST /api/incidents and confirm Command Center updates
        created = client.post(
            "/api/incidents",
            json={
                "name": "Waynad Flash Flood Check",
                "hazard_type": "flash_flood",
                "mode": "active",
                "state": "Kerala",
                "district": "Wayanad",
                "lat": 11.685,
                "lon": 76.132,
                "severity": "high",
            },
        )
        assert created.status_code == 201
        created_id = created.json()["id"]

        ov_after = client.get("/api/command-center/overview?include_demo=false")
        assert ov_after.status_code == 200
        assert ov_after.json()["data_scope"]["active_count"] == 2

        layer_res = client.get(f"/api/incidents/{created_id}/layers/flood")
        assert layer_res.status_code == 200
        assert layer_res.json()["type"] == "FeatureCollection"
    finally:
        app.dependency_overrides.clear()
        db.close()
        outer_tx.rollback()
        conn.close()


def test_geometry_utils_handle_empty_and_invalid_geometries_safely():
    empty_pt = WKTElement("POINT EMPTY", srid=4326)
    assert geom_to_geojson(empty_pt) is None
    assert geom_to_centroid_lonlat(empty_pt) is None
    assert geom_to_bbox(empty_pt) is None
    assert simplify_geom_geojson(empty_pt, tolerance=0.01) is None

    assert geom_to_geojson("NOT A VALID WKT") is None
    assert geom_to_centroid_lonlat(None) is None
    assert geom_to_bbox(None) is None
    assert Point(78.9, 22.5).is_valid
