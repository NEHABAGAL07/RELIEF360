from datetime import datetime, timezone
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient

from app.core.database import get_db
from app.main import app
from app.schemas.incident import AoiOut, TimelineEventOut


def test_aoi_create_and_timeline_endpoints():
    now = datetime(2024, 7, 15, 6, 0, tzinfo=timezone.utc)

    def _override_db():
        yield MagicMock()

    app.dependency_overrides[get_db] = _override_db
    try:
        client = TestClient(app)
        with patch("app.services.incident_service.create_aoi") as mock_aoi:
            mock_aoi.return_value = AoiOut(
                id="aoi_1",
                incident_id="inc_demo_assam_2024",
                name="Mayong Box",
                geometry={"type": "Polygon", "coordinates": [[[92.0, 26.2], [92.1, 26.2], [92.1, 26.3], [92.0, 26.3], [92.0, 26.2]]]},
                area_km2=110.5,
                source_data="operator_drawn",
                is_demo=True,
                created_at=now,
            )
            r = client.post(
                "/api/incidents/inc_demo_assam_2024/aois",
                json={
                    "name": "Mayong Box",
                    "geometry": {"type": "Polygon", "coordinates": [[[92.0, 26.2], [92.1, 26.2], [92.1, 26.3], [92.0, 26.3], [92.0, 26.2]]]},
                },
            )
            assert r.status_code == 201
            assert r.json()["area_km2"] == 110.5

        with patch("app.services.incident_service.get_incident_timeline") as mock_tl:
            mock_tl.return_value = [
                TimelineEventOut(
                    id="scn_1",
                    kind="scene",
                    title="Sentinel-1 (post event)",
                    timestamp=now,
                    status="available",
                    is_demo=True,
                )
            ]
            r = client.get("/api/incidents/inc_demo_assam_2024/timeline")
            assert r.status_code == 200
            assert len(r.json()) == 1
    finally:
        app.dependency_overrides.clear()
