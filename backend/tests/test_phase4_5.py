from unittest.mock import MagicMock, patch
import pytest
from fastapi.testclient import TestClient
from shapely.geometry import Polygon

from app.core.database import get_db
from app.main import app
from app.models.incident import DisasterIncident
from app.services.flood_analysis_service import store_flood_geojson_result
from app.services.infrastructure_service import parse_overpass_payload
from app.services.population_exposure_service import compute_population_exposure


def test_overpass_payload_parser_extracts_roads_bridges_hospitals_and_settlements():
    sample = {
        "elements": [
            {"type": "node", "id": 1, "lat": 26.20, "lon": 92.10},
            {"type": "node", "id": 2, "lat": 26.21, "lon": 92.11},
            {"type": "node", "id": 3, "lat": 26.22, "lon": 92.12, "tags": {"place": "village", "name": "Mayong"}},
            {"type": "node", "id": 4, "lat": 26.16, "lon": 92.19, "tags": {"amenity": "hospital", "name": "Jagiroad CHC"}},
            {"type": "way", "id": 100, "nodes": [1, 2], "tags": {"highway": "secondary", "bridge": "yes", "name": "Kolong Bridge"}},
            {"type": "way", "id": 200, "center": {"lat": 26.21, "lon": 92.11}, "tags": {"building": "school", "name": "Mayong School"}},
        ]
    }
    parsed = parse_overpass_payload(sample)
    assert len(parsed["roads"]) == 1
    assert parsed["roads"][0]["is_bridge"] is True
    assert parsed["roads"][0]["length_m"] > 1000
    assert len(parsed["settlements"]) == 1
    assert parsed["settlements"][0]["name"] == "Mayong"
    asset_types = sorted(a["asset_type"] for a in parsed["assets"])
    assert asset_types == ["bridge", "building", "hospital"]


def test_validation_reference_guard_blocks_flood_result_storage():
    db = MagicMock()
    with pytest.raises(ValueError, match="Validation-reference"):
        store_flood_geojson_result(
            db=db,
            incident_id="inc_1",
            features=[],
            source_data="Copernicus EMS EMSR927",
            pipeline_version="v1",
            data_role="validation_reference",
        )


def test_population_exposure_never_fabricates_when_unconfigured():
    db = MagicMock()
    inc = DisasterIncident(id="inc_real_1", name="Test", hazard_type="flood", is_demo=False)
    poly = Polygon([(92.0, 26.2), (92.1, 26.2), (92.1, 26.3), (92.0, 26.3), (92.0, 26.2)])
    rec = compute_population_exposure(db, inc, poly)
    assert rec.status == "unavailable"
    assert rec.total_exposed is None


def test_impact_endpoints():
    def _override_db():
        yield MagicMock()

    app.dependency_overrides[get_db] = _override_db
    try:
        client = TestClient(app)
        with patch("app.services.flood_analysis_service.get_detailed_impact_summary") as mock_sum:
            mock_sum.return_value = {
                "incident_id": "inc_demo_assam_2024",
                "is_demo": True,
                "population": {"status": "unavailable", "total_exposed": None},
            }
            r = client.get("/api/incidents/inc_demo_assam_2024/impact/summary")
            assert r.status_code == 200
            assert r.json()["population"]["status"] == "unavailable"
    finally:
        app.dependency_overrides.clear()
