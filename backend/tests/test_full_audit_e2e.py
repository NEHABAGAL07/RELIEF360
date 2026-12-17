from datetime import datetime, timezone
from unittest.mock import patch
from fastapi.testclient import TestClient
from geoalchemy2.shape import from_shape
import pytest
from shapely.geometry import LineString, MultiPolygon, Point, Polygon
from sqlalchemy.orm import Session
from starlette.websockets import WebSocketDisconnect

from app.core.config import Settings
from app.core.database import engine, get_db
from app.main import app
from app.models.geospatial import RoadSegment, Settlement
from app.models.incident import DisasterIncident


def _isolated_session():
    conn = engine.connect()
    outer_tx = conn.begin()
    db = Session(bind=conn, join_transaction_mode="create_savepoint")
    return conn, outer_tx, db


def test_incident_crud_filters_and_delete():
    conn, outer_tx, db = _isolated_session()
    app.dependency_overrides[get_db] = lambda: db
    try:
        client = TestClient(app)

        # Create incident with polygon AOI
        create_res = client.post(
            "/api/incidents",
            json={
                "name": "Cuddalore Cyclone Audit",
                "hazard_type": "cyclone",
                "mode": "active",
                "state": "Tamil Nadu",
                "district": "Cuddalore",
                "lat": 11.748,
                "lon": 79.771,
                "severity": "high",
                "affected_area_geojson": {
                    "type": "Polygon",
                    "coordinates": [[[79.70, 11.70], [79.82, 11.70], [79.82, 11.80], [79.70, 11.80], [79.70, 11.70]]],
                },
            },
        )
        assert create_res.status_code == 201
        inc = create_res.json()
        inc_id = inc["id"]
        assert inc["bbox"] is not None

        # Filter by state, district, hazard, severity
        filtered = client.get(
            "/api/incidents?state=Tamil%20Nadu&district=Cuddalore&hazard=cyclone&severity=high&include_demo=false"
        )
        assert filtered.status_code == 200
        assert any(i["id"] == inc_id for i in filtered.json()["items"])

        # Update severity -> persists and increments version
        upd = client.patch(
            f"/api/incidents/{inc_id}",
            json={"severity": "critical", "status": "responding"},
        )
        assert upd.status_code == 200
        assert upd.json()["severity"] == "critical"
        assert upd.json()["version"] == inc["version"] + 1

        # Audit logs recorded
        audits = client.get(f"/api/incidents/{inc_id}/audit-logs")
        assert audits.status_code == 200
        assert len(audits.json()) >= 2

        # Delete incident -> succeeds and subsequent GET returns 404
        del_res = client.delete(f"/api/incidents/{inc_id}")
        assert del_res.status_code == 200
        assert del_res.json()["deleted"] is True
        assert client.get(f"/api/incidents/{inc_id}").status_code == 404
    finally:
        app.dependency_overrides.clear()
        db.close()
        outer_tx.rollback()
        conn.close()


def test_realistic_rescue_routing_isolation_and_resource_contention():
    conn, outer_tx, db = _isolated_session()
    app.dependency_overrides[get_db] = lambda: db
    try:
        inc = DisasterIncident(
            id="inc_audit_ops",
            name="Dhemaji Routing Scenario",
            hazard_type="flood",
            mode="active",
            status="active",
            severity="critical",
            state="Assam",
            district="Dhemaji",
            is_demo=False,
            data_role="official_reported",
            analysis_status="completed",
            centroid_geom=from_shape(Point(94.55, 27.48), srid=4326),
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        db.add(inc)
        db.flush()

        # Three settlements:
        # s1 (Staging Hub) --[r_primary]--> s2 (Town A, connected)
        # s1 --[r_alt1]--> bridge_node --[r_alt2]--> s2
        # s3 (Isolated Island) with NO road edge
        s1 = Settlement(
            id="stl_hub",
            incident_id=inc.id,
            name="Dhemaji Hub",
            settlement_type="town",
            geom=from_shape(Point(94.50, 27.45), srid=4326),
            exposure_status="unexposed",
            isolation_status="connected",
            source_data="OSM",
            is_demo=False,
        )
        s2 = Settlement(
            id="stl_town_a",
            incident_id=inc.id,
            name="Gogamukh Sector",
            settlement_type="village",
            geom=from_shape(Point(94.54, 27.45), srid=4326),
            exposure_status="potentially_exposed",
            isolation_status="connected",
            source_data="OSM",
            is_demo=False,
        )
        s3 = Settlement(
            id="stl_isolated",
            incident_id=inc.id,
            name="Subansiri Char",
            settlement_type="hamlet",
            geom=from_shape(Point(94.68, 27.55), srid=4326),
            exposure_status="potentially_exposed",
            isolation_status="isolated",
            source_data="OSM",
            is_demo=False,
        )
        db.add_all([s1, s2, s3])

        r_primary = RoadSegment(
            id="rd_primary",
            incident_id=inc.id,
            name="NH-15 Main",
            highway_type="primary",
            length_m=4200.0,
            max_speed_kmh=50.0,
            operational_status="open",
            flood_exposed=False,
            u_node="n_hub",
            v_node="n_town_a",
            geom=from_shape(LineString([(94.50, 27.45), (94.54, 27.45)]), srid=4326),
            is_demo=False,
        )
        r_alt_1 = RoadSegment(
            id="rd_alt_1",
            incident_id=inc.id,
            name="North Bypass West",
            highway_type="secondary",
            length_m=3200.0,
            max_speed_kmh=40.0,
            operational_status="open",
            flood_exposed=False,
            u_node="n_hub",
            v_node="n_mid",
            geom=from_shape(LineString([(94.50, 27.45), (94.52, 27.47)]), srid=4326),
            is_demo=False,
        )
        r_alt_2 = RoadSegment(
            id="rd_alt_2",
            incident_id=inc.id,
            name="North Bypass East",
            highway_type="secondary",
            length_m=3300.0,
            max_speed_kmh=40.0,
            operational_status="open",
            flood_exposed=False,
            u_node="n_mid",
            v_node="n_town_a",
            geom=from_shape(LineString([(94.52, 27.47), (94.54, 27.45)]), srid=4326),
            is_demo=False,
        )
        db.add_all([r_primary, r_alt_1, r_alt_2])
        db.flush()

        client = TestClient(app)

        # Scenario 1 & 2: Primary + alternate route between connected settlements
        rt1 = client.post(
            f"/api/incidents/{inc.id}/routes/compute",
            json={"origin_settlement_id": s1.id, "dest_settlement_id": s2.id},
        )
        assert rt1.status_code == 200
        body1 = rt1.json()
        assert body1["primary"]["status"] == "feasible"
        assert body1["alternate"]["status"] == "feasible"

        # Scenario 3: Block NH-15 via field report -> route reroutes cleanly to North Bypass
        fr = client.post(
            f"/api/incidents/{inc.id}/field-reports",
            json={
                "reporter_name": "SDRF Scout",
                "report_type": "road_blocked",
                "target_feature_type": "road",
                "target_feature_id": r_primary.id,
                "operational_status": "blocked",
                "summary": "NH-15 washed out at culvert",
            },
        )
        assert fr.status_code == 201
        rt2 = client.post(
            f"/api/incidents/{inc.id}/routes/compute",
            json={"origin_settlement_id": s1.id, "dest_settlement_id": s2.id},
        )
        assert rt2.status_code == 200
        assert rt2.json()["primary"]["status"] == "feasible"
        assert rt2.json()["primary"]["distance_km"] > 5.0  # took 6.5 km bypass

        # Scenario 4: Completely isolated settlement -> no_route_available (never fabricated)
        rt_iso = client.post(
            f"/api/incidents/{inc.id}/routes/compute",
            json={"origin_settlement_id": s1.id, "dest_settlement_id": s3.id},
        )
        assert rt_iso.status_code == 200
        assert rt_iso.json()["primary"]["status"] == "no_route_available"
        assert rt_iso.json()["primary"]["geometry"] is None

        # Scenario 5 & 6: Competing settlements + insufficient resource rejection
        pri = client.post(f"/api/incidents/{inc.id}/priority/compute")
        assert pri.status_code == 200
        assert pri.json()[0]["settlement_id"] == s3.id  # isolated + exposed ranks highest

        res_add = client.post(
            f"/api/incidents/{inc.id}/resources",
            json={
                "resource_type": "Rescue Boats",
                "unit": "boats",
                "available_quantity": 2,
                "location_name": "Dhemaji Staging",
            },
        )
        assert res_add.status_code == 201
        res_id = res_add.json()["id"]

        recs = client.get(f"/api/incidents/{inc.id}/resources/recommendations")
        assert recs.status_code == 200
        assert recs.json()["recommendations"][0]["settlement_id"] == s3.id

        # Over-allocation returns 400
        bad_alloc = client.post(
            f"/api/incidents/{inc.id}/resources/allocate",
            json={"resource_id": res_id, "quantity": 5, "target_settlement_id": s3.id},
        )
        assert bad_alloc.status_code == 400

        # Valid allocation succeeds
        ok_alloc = client.post(
            f"/api/incidents/{inc.id}/resources/allocate",
            json={"resource_id": res_id, "quantity": 2, "target_settlement_id": s3.id},
        )
        assert ok_alloc.status_code == 200
        assert ok_alloc.json()["remaining_quantity"] == 0

        # Situation report + PDF generation
        rep = client.post(f"/api/incidents/{inc.id}/reports/generate", json={"report_kind": "operational"})
        assert rep.status_code == 201
        rep_id = rep.json()["id"]
        pdf = client.get(f"/api/incidents/{inc.id}/reports/{rep_id}/pdf")
        assert pdf.status_code == 200
        assert pdf.headers["content-type"] == "application/pdf"
    finally:
        app.dependency_overrides.clear()
        db.close()
        outer_tx.rollback()
        conn.close()


def test_command_center_ws_enforces_auth_when_required():
    strict_settings = Settings(
        auth_required=True,
        operator_api_token="op-secret-123",
        field_team_api_token="ft-secret-456",
    )
    client = TestClient(app)
    with patch("app.core.security.get_settings", return_value=strict_settings):
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect("/api/command-center/ws"):
                pass
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect("/api/command-center/ws?token=wrong"):
                pass
        with client.websocket_connect("/api/command-center/ws?token=op-secret-123") as ws:
            msg = ws.receive_json()
            assert msg["type"] in ("snapshot", "error")
