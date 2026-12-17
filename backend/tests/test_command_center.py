import asyncio
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient
from geoalchemy2.shape import from_shape
from shapely.geometry import Point, Polygon
from sqlalchemy.exc import OperationalError, ProgrammingError

from app.core.database import get_db
from app.main import app
from app.models.geospatial import InfrastructureAsset, PopulationExposure, RoadSegment, SatelliteScene, Settlement
from app.models.incident import AuditLog, DisasterIncident, IncidentSource
from app.models.operations import (
    FieldReport,
    NewsItem,
    OfficialAlert,
    PriorityAssessment,
    RescueMission,
    RescueTeam,
    ResourceInventory,
)
from app.services import command_center_service, priority_service


class _FakeExecuteResult:
    def __init__(self, rows):
        self._rows = rows

    def unique(self):
        return self

    def scalars(self):
        return self

    def all(self):
        return self._rows

    def first(self):
        return self._rows[0] if self._rows else None


def _build_mock_db(table_map):
    db = MagicMock()

    def _execute(stmt):
        text_sql = str(stmt).lower()
        for key, rows in table_map.items():
            if f"from {key}" in text_sql:
                return _FakeExecuteResult(rows)
        return _FakeExecuteResult([])

    db.execute.side_effect = _execute
    return db


def test_national_overview_never_fabricates_population_when_unavailable():
    now = datetime(2026, 12, 17, 6, 0, tzinfo=timezone.utc)
    inc = DisasterIncident(
        id="inc_demo_1",
        name="Assam Floods (DEMO)",
        hazard_type="flood",
        mode="demo",
        status="active",
        severity="high",
        is_demo=True,
        data_role="demo",
        analysis_status="completed",
        created_at=now,
        updated_at=now,
    )
    pop_unavail = PopulationExposure(
        id="pop_1",
        incident_id="inc_demo_1",
        status="unavailable",
        total_exposed=None,
        processing_timestamp=now,
        is_demo=True,
    )
    team = RescueTeam(
        id="team_1",
        incident_id="inc_demo_1",
        name="NDRF Bravo",
        team_type="Boats",
        status="deployed",
        is_demo=True,
        updated_at=now,
    )
    hosp = InfrastructureAsset(
        id="hosp_1",
        incident_id="inc_demo_1",
        asset_type="hospital",
        name="District Hospital",
        geom=from_shape(Point(92.18, 26.21), srid=4326),
        operational_status="open",
        is_demo=True,
        created_at=now,
    )
    shelter = InfrastructureAsset(
        id="shl_1",
        incident_id="inc_demo_1",
        asset_type="shelter",
        name="School Camp",
        geom=from_shape(Point(92.14, 26.23), srid=4326),
        operational_status="open",
        is_demo=True,
        created_at=now,
    )

    db = _build_mock_db({
        "disaster_incidents": [inc],
        "population_exposures": [pop_unavail],
        "official_alerts": [],
        "app_notifications": [],
        "rescue_teams": [team],
        "infrastructure_assets": [hosp, shelter],
        "satellite_scenes": [],
    })

    overview = command_center_service.get_national_overview(db)
    kpi_map = {k["id"]: k for k in overview["kpis"]}

    assert kpi_map["active_disasters"]["value"] == 1
    assert kpi_map["active_disasters"]["is_demo"] is True
    assert kpi_map["people_affected"]["value"] is None
    assert kpi_map["people_affected"]["display_value"] == "N/A"
    assert kpi_map["people_affected"]["status"] == "unavailable"
    assert kpi_map["active_rescue_teams"]["value"] == 1
    assert kpi_map["operational_hospitals"]["value"] == 1
    assert kpi_map["active_relief_shelters"]["value"] == 1


def test_intelligence_differentiates_epistemic_classes():
    now = datetime(2026, 12, 17, 6, 0, tzinfo=timezone.utc)
    inc = DisasterIncident(
        id="inc_1",
        name="Brahmaputra Flood",
        hazard_type="flood",
        mode="active",
        status="active",
        state="Assam",
        district="Morigaon",
        severity="critical",
        centroid_geom=from_shape(Point(92.12, 26.20), srid=4326),
        is_demo=False,
        data_role="official_reported",
        analysis_status="completed",
        created_at=now,
        updated_at=now,
        sources=[
            IncidentSource(
                id="src_1",
                incident_id="inc_1",
                source_organization="ASDMA",
                external_ref="ASDMA-1",
                official_verification_status="official_verified",
                retrieval_timestamp=now,
            )
        ],
    )
    pa = PriorityAssessment(
        id="pri_1",
        incident_id="inc_1",
        settlement_id="stl_1",
        settlement_name="Raja Mayong Char",
        total_score=93.5,
        rank=1,
        factor_breakdown={"flood_exposure": 35.0, "road_isolation": 35.0},
        weights_used={"flood_exposure": 0.35, "road_isolation": 0.35},
        pipeline_version="priority-v1",
        is_demo=False,
        computed_at=now,
    )
    stl = Settlement(
        id="stl_1",
        incident_id="inc_1",
        name="Raja Mayong Char",
        geom=from_shape(Point(92.05, 26.24), srid=4326),
        exposure_status="potentially_exposed",
        isolation_status="isolated",
        is_demo=False,
    )
    alert = OfficialAlert(
        id="alt_1",
        incident_id="inc_1",
        headline="Red Flood Warning",
        hazard_category="flood",
        severity="critical",
        issuer="CWC",
        dedup_hash="h1",
        retrieved_at=now,
    )
    news = NewsItem(
        id="nw_1",
        incident_id="inc_1",
        headline="Unverified social report of embankment breach",
        hazard_category="flood",
        publisher="Local Daily",
        source_url="https://example.com/news",
        dedup_hash="n1",
        retrieved_at=now,
    )

    db = _build_mock_db({
        "disaster_incidents": [inc],
        "priority_assessments": [pa],
        "settlements": [stl],
        "road_segments": [],
        "infrastructure_assets": [],
        "field_reports": [],
        "population_exposures": [],
        "vulnerability_assessments": [],
        "official_alerts": [alert],
        "news_items": [news],
    })

    intel = priority_service.compute_national_intelligence(db)
    assert intel["epistemic_counts"]["verified_observation"] >= 2
    assert intel["epistemic_counts"]["rule_based_recommendation"] >= 1
    assert intel["epistemic_counts"]["unverified_report"] == 1
    assert intel["items"][0]["risk_score"] == 93.5
    assert intel["items"][0]["coordinates"] == [92.05, 26.24]


def test_operations_status_handles_missing_capacity_and_buckets_resources():
    now = datetime(2026, 12, 17, 6, 0, tzinfo=timezone.utc)
    inc = DisasterIncident(
        id="inc_1",
        name="Test",
        hazard_type="flood",
        status="active",
        created_at=now,
        updated_at=now,
    )
    teams = [
        RescueTeam(
            id="t1",
            incident_id="inc_1",
            name="Boat Team",
            team_type="Water",
            status="deployed",
            current_geom=from_shape(Point(92.13, 26.19), srid=4326),
            updated_at=now,
        ),
        RescueTeam(id="t2", incident_id="inc_1", name="Standby", team_type="Medical", status="available", updated_at=now),
    ]
    facilities = [
        InfrastructureAsset(
            id="h1",
            incident_id="inc_1",
            asset_type="hospital",
            name="CHC",
            geom=from_shape(Point(92.19, 26.15), srid=4326),
            operational_status="open",
            created_at=now,
        ),
        InfrastructureAsset(
            id="s1",
            incident_id="inc_1",
            asset_type="shelter",
            name="High School Camp",
            geom=from_shape(Point(92.14, 26.23), srid=4326),
            operational_status="open",
            attributes={"capacity": 200, "occupancy": 85},
            created_at=now,
        ),
    ]
    resources = [
        ResourceInventory(
            id="r1",
            incident_id="inc_1",
            resource_type="Inflatable Rescue Boats",
            unit="boats",
            available_quantity=6,
            allocated_quantity=2,
            location_name="Hub",
        ),
        ResourceInventory(
            id="r2",
            incident_id="inc_1",
            resource_type="Emergency Medical Kits",
            unit="kits",
            available_quantity=100,
            allocated_quantity=40,
            location_name="Hub",
        ),
    ]
    missions = [
        RescueMission(id="m1", incident_id="inc_1", title="M1", priority_level="critical", status="planned", updated_at=now),
        RescueMission(id="m2", incident_id="inc_1", title="M2", priority_level="high", status="active", updated_at=now),
    ]

    db = _build_mock_db({
        "disaster_incidents": [inc],
        "rescue_teams": teams,
        "infrastructure_assets": facilities,
        "resource_inventories": resources,
        "rescue_missions": missions,
        "field_reports": [],
    })

    ops = command_center_service.get_operations_status(db)
    assert ops["rescue_teams"]["total_registered"] == 2
    assert ops["rescue_teams"]["deployed"] == 1
    assert ops["rescue_teams"]["available"] == 1
    assert ops["rescue_teams"]["teams"][0]["last_reported_coords"] == [92.13, 26.19]
    assert ops["hospitals"]["capacity_total"] is None
    assert ops["hospitals"]["capacity_status"] == "unavailable"
    assert ops["relief_shelters"]["total_capacity"] == 200
    assert ops["relief_shelters"]["occupancy"] == 85
    assert ops["relief_shelters"]["available_capacity"] == 115
    assert ops["resources"]["categories"]["rescue_boats"]["remaining"] == 4
    assert ops["resources"]["categories"]["medical_supplies"]["remaining"] == 60
    assert ops["rescue_requests"]["pending"] == 1
    assert ops["rescue_requests"]["assigned"] == 1
    assert ops["rescue_requests"]["high_priority"] == 2


def test_command_center_endpoints_and_websocket():
    now = datetime(2026, 12, 17, 6, 0, tzinfo=timezone.utc)

    def _override_db():
        yield MagicMock()

    app.dependency_overrides[get_db] = _override_db
    try:
        client = TestClient(app)

        with patch("app.services.command_center_service.get_national_overview") as m_ov:
            m_ov.return_value = {
                "last_updated": now,
                "data_scope": {"total_incidents": 1, "active_count": 1, "demo_count": 1, "historical_count": 0, "has_demo_data": True, "include_demo": True},
                "kpis": [],
                "severity_breakdown": {"critical": 0, "high": 1, "moderate": 0, "low": 0, "unknown": 0},
                "last_satellite_observation": {"available": False, "notice": "None", "is_demo": False},
            }
            r = client.get("/api/command-center/overview")
            assert r.status_code == 200
            assert r.json()["data_scope"]["active_count"] == 1

        with patch("app.services.command_center_service.get_national_map_layers") as m_map:
            m_map.return_value = {
                "generated_at": now.isoformat(),
                "default_center": [78.9629, 22.5937],
                "default_zoom": 4.3,
                "boundaries_available": False,
                "boundaries_notice": "No boundaries",
                "observation_summary": {"available": False, "notice": "None", "is_demo": False},
                "layers": {"active_disasters": {"type": "FeatureCollection", "layer": "active_disasters", "status": "empty", "source_attribution": "RESQ-X", "features": []}},
            }
            r = client.get("/api/command-center/map-layers")
            assert r.status_code == 200
            assert "layers" in r.json()

        with patch("app.services.priority_service.compute_national_intelligence") as m_int:
            m_int.return_value = {
                "generated_at": now,
                "methodology": "Deterministic",
                "total_items": 0,
                "epistemic_counts": {"verified_observation": 0, "model_prediction": 0, "rule_based_recommendation": 0, "unverified_report": 0},
                "items": [],
            }
            r = client.get("/api/command-center/intelligence")
            assert r.status_code == 200
            assert r.json()["methodology"] == "Deterministic"

        with patch("app.api.command_center._fetch_activity_json") as m_ws:
            m_ws.return_value = {
                "generated_at": now.isoformat(),
                "total": 1,
                "events": [
                    {
                        "id": "evt_1",
                        "activity_type": "disaster_reported",
                        "description": "Demo flood event",
                        "timestamp": now.isoformat(),
                        "location": "Morigaon, Assam",
                        "category": "flood",
                        "severity": "high",
                        "source": "RESQ-X",
                        "verification_status": "demo",
                        "incident_id": "inc_1",
                        "coordinates": [92.12, 26.2],
                        "is_demo": True,
                    }
                ],
            }
            with client.websocket_connect("/api/command-center/ws") as ws:
                msg = ws.receive_json()
                assert msg["type"] == "snapshot"
                assert len(msg["events"]) == 1
    finally:
        app.dependency_overrides.clear()


def test_national_map_layers_activity_and_situation_report_synthesis():
    now = datetime(2026, 12, 17, 6, 0, tzinfo=timezone.utc)
    inc = DisasterIncident(
        id="inc_1",
        name="Assam Floods (DEMO)",
        hazard_type="flood",
        mode="demo",
        status="active",
        state="Assam",
        district="Morigaon",
        severity="high",
        centroid_geom=from_shape(Point(92.12, 26.20), srid=4326),
        is_demo=True,
        data_role="demo",
        analysis_status="completed",
        version=1,
        created_at=now,
        updated_at=now,
    )
    scene = SatelliteScene(
        id="scn_1",
        incident_id="inc_1",
        provider="demo_sample",
        scene_id="S1_DEMO",
        sensor="Sentinel-1",
        role="post_event",
        acquisition_time=now,
        is_demo=True,
        created_at=now,
    )
    fr = FieldReport(
        id="frp_1",
        incident_id="inc_1",
        reporter_name="Insp. Das",
        report_type="bridge_blocked",
        summary="Causeway blocked",
        operational_status="blocked",
        verification_status="field_confirmed",
        is_demo=True,
        created_at=now,
    )
    aud = AuditLog(
        id="aud_1",
        incident_id="inc_1",
        actor_role="operator",
        action="incident_created",
        entity_type="DisasterIncident",
        created_at=now,
    )

    db = _build_mock_db({
        "disaster_incidents": [inc],
        "satellite_scenes": [scene],
        "field_reports": [fr],
        "audit_logs": [aud],
        "official_alerts": [],
        "news_items": [],
        "app_notifications": [],
        "rescue_missions": [],
        "rescue_teams": [],
        "flood_results": [],
        "flood_polygons": [],
        "vulnerability_assessments": [],
        "population_exposures": [],
        "infrastructure_assets": [],
        "settlements": [],
        "places": [],
        "priority_assessments": [],
        "road_segments": [],
        "resource_inventories": [],
        "situation_reports": [],
    })

    layers_res = command_center_service.get_national_map_layers(db)
    assert layers_res["layers"]["active_disasters"]["status"] == "available"
    assert len(layers_res["layers"]["active_disasters"]["features"]) == 1
    assert layers_res["boundaries_available"] is False
    assert layers_res["observation_summary"]["sensor"] == "Sentinel-1"

    feed_res = command_center_service.get_activity_feed(db)
    event_types = {e["activity_type"] for e in feed_res["events"]}
    assert "disaster_reported" in event_types
    assert "field_report_received" in event_types
    assert "satellite_updated" in event_types

    sitrep = asyncio.run(command_center_service.build_or_get_situation_report(db, persist=False))
    assert sitrep["generation_mode"] == "deterministic_verified"
    assert sitrep["is_demo"] is True
    assert sitrep["sections"]["affected_population"]["display_value"] == "N/A"
    assert "DEMO" in sitrep["narrative_summary"]


def test_sqlalchemy_error_returns_clean_503():
    cases = [
        (
            OperationalError(
                "SELECT 1",
                {},
                Exception('connection to server at "localhost" (::1), port 5432 failed: FATAL: role "resqx" does not exist'),
            ),
            503,
            "db_auth_failed",
        ),
        (
            OperationalError("SELECT 1", {}, Exception('FATAL: database "resqx" does not exist')),
            503,
            "db_not_found",
        ),
        (
            OperationalError("SELECT 1", {}, Exception("connection to server at \"localhost\", port 5433 failed: Connection refused")),
            503,
            "pg_server_unavailable",
        ),
        (
            ProgrammingError("SELECT * FROM disaster_incidents", {}, Exception("permission denied for table disaster_incidents")),
            503,
            "db_permission_denied",
        ),
        (
            ProgrammingError("SELECT PostGIS_Version()", {}, Exception('type "geometry" does not exist')),
            503,
            "postgis_missing",
        ),
        (
            ProgrammingError(
                "SELECT * FROM disaster_incidents",
                {},
                Exception('relation "disaster_incidents" does not exist'),
            ),
            503,
            "schema_not_migrated",
        ),
    ]

    for err, expected_status, expected_code in cases:
        def _override(exc=err):
            db = MagicMock()
            db.execute.side_effect = exc
            yield db

        app.dependency_overrides[get_db] = _override
        try:
            client = TestClient(app)
            resp = client.get("/api/command-center/overview")
            assert resp.status_code == expected_status
            assert resp.json()["error_code"] == expected_code
            assert resp.json()["detail"]
        finally:
            app.dependency_overrides.clear()


def test_optional_llm_narrative_provider_dispatch(monkeypatch):
    class _FakeResp:
        def __init__(self, status_code, payload):
            self.status_code = status_code
            self._payload = payload

        def json(self):
            return self._payload

    class _FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, **kwargs):
            if "generativelanguage" in url:
                return _FakeResp(200, {"candidates": [{"content": {"parts": [{"text": "Gemini grounded summary."}]}}]})
            if "api/generate" in url:
                return _FakeResp(200, {"response": "Ollama grounded summary."})
            return _FakeResp(500, {})

    monkeypatch.setattr(command_center_service.httpx, "AsyncClient", _FakeAsyncClient)

    class _Cfg:
        llm_provider = "gemini"
        llm_api_key = "test-key"
        llm_base_url = ""
        llm_model = "gemini-2.0-flash"

    monkeypatch.setattr(command_center_service, "get_settings", lambda: _Cfg())
    text, mode = asyncio.run(command_center_service._optional_llm_narrative({"active": 1}))
    assert text == "Gemini grounded summary."
    assert mode == "llm_gemini:gemini-2.0-flash"

    _Cfg.llm_provider = "ollama"
    _Cfg.llm_api_key = ""
    _Cfg.llm_model = "llama3.1"
    text2, mode2 = asyncio.run(command_center_service._optional_llm_narrative({"active": 1}))
    assert text2 == "Ollama grounded summary."
    assert mode2 == "llm_ollama:llama3.1"


def test_websocket_disconnect_and_db_error_frames(caplog):
    from starlette.websockets import WebSocketDisconnect

    now = datetime(2026, 12, 17, 6, 0, tzinfo=timezone.utc)
    with caplog.at_level("WARNING"):
        client = TestClient(app)

        # Case 1: immediate client disconnect after snapshot should not log DB error
        with patch("app.api.command_center._fetch_activity_json") as m_ws:
            m_ws.return_value = {"generated_at": now.isoformat(), "total": 0, "events": []}
            with client.websocket_connect("/api/command-center/ws") as ws:
                assert ws.receive_json()["type"] == "snapshot"
        assert "WS initial activity fetch failed" not in caplog.text

        # Case 2: DB failure sends structured error frame cleanly
        with patch("app.api.command_center._fetch_activity_json", side_effect=OperationalError("SELECT 1", {}, Exception("role resqx does not exist"))):
            with client.websocket_connect("/api/command-center/ws") as ws:
                err_frame = ws.receive_json()
                assert err_frame["type"] == "error"
                assert err_frame["error_code"] == "db_auth_failed"

        # Case 3: direct helper handles WebSocketDisconnect on send_json cleanly
        with patch("app.api.command_center._fetch_activity_json", side_effect=WebSocketDisconnect(code=1006)):
            with client.websocket_connect("/api/command-center/ws") as ws:
                assert ws.receive_json()["type"] == "error"


def test_validation_guards_across_services_and_routes(monkeypatch):
    import httpx
    from app.api import map_config as map_config_api
    from app.services import incident_service

    # Negative priority weights rejected cleanly with 400
    def _override_db():
        db = MagicMock()
        db.get.return_value = DisasterIncident(id="inc_1", name="Test", hazard_type="flood", is_demo=False)
        yield db

    app.dependency_overrides[get_db] = _override_db
    try:
        client = TestClient(app)
        resp = client.post("/api/incidents/inc_1/priority/compute", json={"weights": {"flood_exposure": -0.5}})
        assert resp.status_code == 400

        # Unknown map layer returns 400 instead of 200
        resp_layer = client.get("/api/incidents/inc_1/layers/unknown_layer_xyz")
        assert resp_layer.status_code == 400

        # Saved-incident toggle requires operator/field_team when AUTH_REQUIRED=true
        with patch("app.core.security.get_settings") as m_sec:
            m_sec.return_value = MagicMock(auth_required=True, operator_api_token="op", field_team_api_token="ft")
            assert client.post("/api/saved-incidents/inc_1/toggle").status_code == 401

        # Satellite discovery rejects start_date > end_date
        resp_sat = client.post(
            "/api/satellite/discover/sentinel1",
            json={"start_date": "2026-07-01T00:00:00Z", "end_date": "2026-06-01T00:00:00Z"},
        )
        assert resp_sat.status_code == 400

        # Custom tile proxy returns 504 on timeout instead of unhandled 500
        class _TimeoutClient:
            def __init__(self, *args, **kwargs):
                pass
            async def __aenter__(self):
                return self
            async def __aexit__(self, *args):
                return False
            async def get(self, url):
                raise httpx.TimeoutException("timed out")

        monkeypatch.setattr(map_config_api, "get_settings", lambda: MagicMock(basemap_custom_url="https://tiles.example.com/{z}/{x}/{y}.png"))
        monkeypatch.setattr(map_config_api.httpx, "AsyncClient", _TimeoutClient)
        assert client.get("/api/map/tiles/5/22/13").status_code == 504
        assert incident_service is not None
    finally:
        app.dependency_overrides.clear()
