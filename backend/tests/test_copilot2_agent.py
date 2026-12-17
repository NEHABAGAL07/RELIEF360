from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from geoalchemy2.shape import from_shape
import pytest
from shapely.geometry import LineString, MultiPolygon, Point, Polygon
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

import app.core.database as db_module
from app.core.config import get_settings
from app.main import app
from app.models.geospatial import (
    FloodPolygon,
    FloodResult,
    InfrastructureAsset,
    RoadSegment,
    Settlement,
)
from app.models.incident import DisasterIncident
from app.models.operations import RescueRoute


def _real_db_available() -> bool:
    try:
        eng = create_engine(get_settings().normalized_database_url, pool_pre_ping=True)
        with eng.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def test_copilot2_tools_listing_exposes_all_17_tools(client):
    resp = client.get("/api/copilot/tools")
    assert resp.status_code == 200
    tools = {t["name"] for t in resp.json()["tools"]}
    expected = {
        "get_incident_details",
        "get_active_disaster_alerts",
        "get_national_intelligence",
        "get_flood_progression",
        "get_impact_assessment",
        "get_population_exposure",
        "get_affected_infrastructure",
        "get_isolated_settlements",
        "get_settlement_priority",
        "get_rescue_routes",
        "get_available_resources",
        "get_resource_recommendations",
        "get_mission_status",
        "get_field_reports",
        "get_satellite_observations",
        "get_shelter_information",
        "generate_situation_report",
    }
    assert expected.issubset(tools)


def test_copilot2_status_reports_version_and_count(client):
    resp = client.get("/api/copilot/status")
    assert resp.status_code == 200
    body = resp.json()
    assert body["version"] == "2.0"
    assert body["tool_count"] >= 17


@pytest.mark.skipif(not _real_db_available(), reason="PostgreSQL+PostGIS not available")
def test_copilot2_full_agent_workflow_tools_followups_isolation_rbac_and_actions(monkeypatch):
    monkeypatch.setenv("AUTH_REQUIRED", "false")
    get_settings.cache_clear()

    real_engine = create_engine(get_settings().normalized_database_url, pool_pre_ping=True)
    RealSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=real_engine)
    orig_session_local = db_module.SessionLocal
    orig_overrides = dict(app.dependency_overrides)

    db_module.SessionLocal = RealSessionLocal
    app.dependency_overrides.clear()
    created_inc_id = None
    conv_id_alice = None

    with TestClient(app) as client:
        try:
            # 1. Create incident + populate settlements, shelter, blocked road, route, flood result
            inc_resp = client.post(
                "/api/incidents",
                json={
                    "name": "Copilot2 Integration Test Flood",
                    "hazard_type": "flood",
                    "mode": "active",
                    "status": "active",
                    "state": "Assam",
                    "district": "Morigaon",
                    "severity": "critical",
                    "lat": 26.25,
                    "lon": 92.34,
                    "affected_area_geojson": {
                        "type": "Polygon",
                        "coordinates": [[[92.25, 26.15], [92.45, 26.15], [92.45, 26.35], [92.25, 26.35], [92.25, 26.15]]],
                    },
                    "source_organization": "ASDMA Test",
                },
            )
            assert inc_resp.status_code == 201, inc_resp.text
            created_inc_id = inc_resp.json()["id"]

            with RealSessionLocal() as sdb:
                stl_isolated = Settlement(
                    incident_id=created_inc_id,
                    name="Majuli Char North",
                    settlement_type="village",
                    geom=from_shape(Point(92.36, 26.26), srid=4326),
                    exposure_status="potentially_exposed",
                    isolation_status="isolated",
                    priority_score=89.5,
                )
                stl_connected = Settlement(
                    incident_id=created_inc_id,
                    name="Morigaon Town",
                    settlement_type="town",
                    geom=from_shape(Point(92.34, 26.24), srid=4326),
                    exposure_status="unexposed",
                    isolation_status="connected",
                    priority_score=32.0,
                )
                shelter = InfrastructureAsset(
                    incident_id=created_inc_id,
                    asset_type="shelter",
                    name="District Relief Camp A",
                    geom=from_shape(Point(92.34, 26.24), srid=4326),
                    operational_status="open",
                    exposure_status="unexposed",
                    attributes={"capacity": 250},
                )
                road = RoadSegment(
                    incident_id=created_inc_id,
                    name="NH-37 Link Spur",
                    highway_type="secondary",
                    geom=from_shape(LineString([(92.34, 26.24), (92.36, 26.26)]), srid=4326),
                    flood_exposed=True,
                    operational_status="blocked",
                )
                fld = FloodResult(
                    incident_id=created_inc_id,
                    source_data="Copernicus Sentinel-1 Test",
                    acquisition_date=datetime.now(timezone.utc),
                    status="completed",
                    processing_method="sar_otsu_test",
                    total_area_km2=14.8,
                    confidence=0.88,
                )
                sdb.add_all([stl_isolated, stl_connected, shelter, road, fld])
                sdb.flush()
                fpoly = FloodPolygon(
                    flood_result_id=fld.id,
                    incident_id=created_inc_id,
                    geom=from_shape(
                        MultiPolygon([Polygon([(92.35, 26.25), (92.37, 26.25), (92.37, 26.27), (92.35, 26.27), (92.35, 26.25)])]),
                        srid=4326,
                    ),
                    area_km2=4.2,
                    severity_class="high",
                    source_data="Copernicus Sentinel-1 Test",
                )
                alt_route = RescueRoute(
                    incident_id=created_inc_id,
                    origin_name="District Staging Depot",
                    destination_name="Majuli Char North",
                    route_kind="alternate",
                    status="feasible",
                    geom=from_shape(LineString([(92.32, 26.22), (92.35, 26.23), (92.36, 26.26)]), srid=4326),
                    distance_km=6.4,
                    estimated_time_min=22.0,
                )
                sdb.add_all([fpoly, alt_route])
                sdb.commit()

            # Compute priorities & register team + resources
            pri_r = client.post(f"/api/incidents/{created_inc_id}/priority/compute")
            assert pri_r.status_code == 200

            team_r = client.post(
                f"/api/incidents/{created_inc_id}/teams",
                json={"name": "NDRF Boat Squad 7", "team_type": "Watercraft", "capacity": 12, "lat": 26.24, "lon": 92.34},
                headers={"X-RELIEF360-Role": "operator"},
            )
            assert team_r.status_code == 201

            res_r = client.post(
                f"/api/incidents/{created_inc_id}/resources",
                json={"resource_type": "boats", "unit": "boats", "available_quantity": 6, "location_name": "Morigaon Depot"},
                headers={"X-RELIEF360-Role": "operator"},
            )
            assert res_r.status_code == 201

            # 2. Test invoking every single one of the 17 tools directly via API
            tools_resp = client.get("/api/copilot/tools").json()["tools"]
            for t in tools_resp:
                tname = t["name"]
                if tname == "generate_situation_report":
                    continue  # tested below with dedicated assertion
                inv = client.post(
                    f"/api/copilot/tools/{tname}",
                    json={"incident_id": created_inc_id, "params": {}},
                )
                assert inv.status_code == 200, f"Tool {tname} failed: {inv.text}"
                body = inv.json()
                assert body["tool_name"] == tname
                assert "source" in body
                assert "freshness_timestamp" in body

            # Unknown tool returns 404
            bad_tool = client.post("/api/copilot/tools/nonexistent_tool", json={"incident_id": created_inc_id})
            assert bad_tool.status_code == 404

            # 3. Multi-turn conversational intelligence & follow-up pronoun resolution
            alice_headers = {"X-RELIEF360-Role": "operator", "X-User-Id": "alice"}
            q1 = client.post(
                "/api/copilot/query",
                json={"incident_id": created_inc_id, "question": "Which settlements are isolated?"},
                headers=alice_headers,
            )
            assert q1.status_code == 200, q1.text
            d1 = q1.json()
            conv_id_alice = d1["conversation_id"]
            assert conv_id_alice
            assert "Majuli Char North" in d1["answer"]
            assert len(d1["tool_calls"]) >= 1

            q2 = client.post(
                "/api/copilot/query",
                json={"conversation_id": conv_id_alice, "question": "Which one is the most critical?"},
                headers=alice_headers,
            )
            assert q2.status_code == 200, q2.text
            d2 = q2.json()
            assert d2["active_settlement"]["name"] == "Majuli Char North"

            q3 = client.post(
                "/api/copilot/query",
                json={"conversation_id": conv_id_alice, "question": "Show its alternate route"},
                headers=alice_headers,
            )
            assert q3.status_code == 200, q3.text
            d3 = q3.json()
            assert "6.4 km" in d3["answer"]
            assert any(wa["action_type"] == "highlight_settlement" for wa in d3["workspace_actions"])

            q4 = client.post(
                "/api/copilot/query",
                json={"conversation_id": conv_id_alice, "question": "How many resources are available there?"},
                headers=alice_headers,
            )
            assert q4.status_code == 200, q4.text
            assert "boats" in q4.json()["answer"].lower()

            # 4. Conversation isolation across users
            bob_headers = {"X-RELIEF360-Role": "operator", "X-User-Id": "bob"}
            bob_get = client.get(f"/api/copilot/conversations/{conv_id_alice}", headers=bob_headers)
            assert bob_get.status_code == 404
            bob_query = client.post(
                "/api/copilot/query",
                json={"conversation_id": conv_id_alice, "question": "Steal session"},
                headers=bob_headers,
            )
            assert bob_query.status_code == 403

            alice_list = client.get("/api/copilot/conversations", headers=alice_headers)
            assert alice_list.status_code == 200
            assert any(c["id"] == conv_id_alice for c in alice_list.json()["conversations"])

            # 5. Controlled critical action staging + RBAC approval + anti-double-execute
            q_act = client.post(
                "/api/copilot/query",
                json={"conversation_id": conv_id_alice, "question": "Assign rescue team and allocate boats to Majuli Char North"},
                headers=alice_headers,
            )
            assert q_act.status_code == 200, q_act.text
            props = q_act.json()["proposed_actions"]
            assert len(props) >= 2
            team_prop = next(p for p in props if p["action_type"] == "assign_team")
            alloc_prop = next(p for p in props if p["action_type"] == "allocate_resource")
            assert team_prop["status"] == "pending_approval"
            assert team_prop["requires_approval"] is True

            # Viewer & field_team cannot approve
            for bad_role in ("viewer", "field_team"):
                r_bad = client.post(
                    f"/api/copilot/actions/{team_prop['id']}/approve",
                    json={"note": "unauthorized"},
                    headers={"X-RELIEF360-Role": bad_role, "X-User-Id": "alice"},
                )
                assert r_bad.status_code == 403

            # Operator approves team dispatch & resource allocation
            r_app_team = client.post(
                f"/api/copilot/actions/{team_prop['id']}/approve",
                json={"note": "Approved by district emergency commander"},
                headers=alice_headers,
            )
            assert r_app_team.status_code == 200, r_app_team.text
            assert r_app_team.json()["status"] == "executed"
            assert r_app_team.json()["decided_by"] == "operator"

            # Re-approving executed proposal returns 409 conflict
            r_dup = client.post(
                f"/api/copilot/actions/{team_prop['id']}/approve",
                json={},
                headers=alice_headers,
            )
            assert r_dup.status_code == 409

            r_app_res = client.post(
                f"/api/copilot/actions/{alloc_prop['id']}/approve",
                json={"note": "Confirmed stock dispatch"},
                headers=alice_headers,
            )
            assert r_app_res.status_code == 200
            assert r_app_res.json()["execution_result_json"]["remaining_quantity"] == 4

            # Evacuation advisory never auto-executes
            q_evac = client.post(
                "/api/copilot/query",
                json={"conversation_id": conv_id_alice, "question": "Order evacuation for Majuli Char North"},
                headers=alice_headers,
            )
            assert q_evac.status_code == 200
            evac_props = [p for p in q_evac.json()["proposed_actions"] if p["action_type"] == "confirm_evacuation_plan"]
            assert len(evac_props) == 1
            assert evac_props[0]["status"] == "pending_approval"

            # Reject flow works cleanly
            r_rej = client.post(
                f"/api/copilot/actions/{evac_props[0]['id']}/reject",
                json={"note": "Hold until daytime"},
                headers=alice_headers,
            )
            assert r_rej.status_code == 200
            assert r_rej.json()["status"] == "rejected"

            # 6. Situation report generation + PDF download
            q_rep = client.post(
                "/api/copilot/query",
                json={"conversation_id": conv_id_alice, "question": "Generate a complete flood situation report for Assam"},
                headers=alice_headers,
            )
            assert q_rep.status_code == 200
            open_rep = next((a for a in q_rep.json()["workspace_actions"] if a["action_type"] == "open_report"), None)
            assert open_rep is not None
            pdf_r = client.get(open_rep["params"]["pdf_url"])
            assert pdf_r.status_code == 200
            assert pdf_r.headers["content-type"] == "application/pdf"

            # 7. Predictive risk, rescue plan, monitoring digest, field report intake + duplicate detection
            risk_r = client.get(f"/api/copilot/predictive-risk?incident_id={created_inc_id}")
            assert risk_r.status_code == 200
            assert risk_r.json()["settlement_risks"][0]["risk_classification"] in ("critical", "high")

            plan_r = client.get(f"/api/copilot/rescue-plan?incident_id={created_inc_id}")
            assert plan_r.status_code == 200
            assert len(plan_r.json()["plans"]) >= 1

            mon_r = client.get(f"/api/copilot/monitoring?incident_id={created_inc_id}")
            assert mon_r.status_code == 200
            assert mon_r.json()["total_events"] >= 1

            fr1 = client.post(
                "/api/copilot/field-report/analyze",
                json={
                    "incident_id": created_inc_id,
                    "raw_text": "Bridge collapsed near Sector 4 at 26.255, 92.345",
                    "reporter_name": "Team Bravo",
                    "submit": True,
                },
                headers={"X-RELIEF360-Role": "field_team"},
            )
            assert fr1.status_code == 200, fr1.text
            assert fr1.json()["structured_report"]["report_type"] == "bridge_blocked"
            assert fr1.json()["submitted"] is True

            fr2 = client.post(
                "/api/copilot/field-report/analyze",
                json={
                    "incident_id": created_inc_id,
                    "raw_text": "Bridge collapsed near Sector 4",
                    "submit": False,
                },
                headers={"X-RELIEF360-Role": "field_team"},
            )
            assert fr2.status_code == 200
            assert len(fr2.json()["potential_duplicates"]) >= 1
            assert "GPS coordinates (lat/lon)" in fr2.json()["missing_fields"]

            # 8. LLM failure graceful fallback + invalid incident ID handling
            bad_inc = client.post(
                "/api/copilot/query",
                json={"incident_id": "inc_does_not_exist", "question": "Status?"},
                headers=alice_headers,
            )
            assert bad_inc.status_code == 200
            assert bad_inc.json()["status"] == "no_incident"

            with patch("app.services.copilot_service.get_llm_status", return_value={"configured": True, "provider": "openai", "model": "gpt-test"}), \
                 patch("app.services.copilot_service.generate_llm_completion", new=AsyncMock(return_value={"status": "error", "error": "upstream_timeout"})):
                fallback_r = client.post(
                    "/api/copilot/query",
                    json={"incident_id": created_inc_id, "question": "Summarize isolated settlements"},
                    headers=alice_headers,
                )
                assert fallback_r.status_code == 200
                fb = fallback_r.json()
                assert fb["mode"] == "grounded_deterministic"
                assert fb["llm_error"] == "upstream_timeout"
                assert "Majuli Char North" in fb["answer"]

            # Cleanup conversation
            del_r = client.delete(f"/api/copilot/conversations/{conv_id_alice}", headers=alice_headers)
            assert del_r.status_code == 200
        finally:
            if created_inc_id:
                with RealSessionLocal() as sdb:
                    inc = sdb.get(DisasterIncident, created_inc_id)
                    if inc:
                        sdb.delete(inc)
                        sdb.commit()
            db_module.SessionLocal = orig_session_local
            app.dependency_overrides.clear()
            app.dependency_overrides.update(orig_overrides)
            get_settings.cache_clear()
