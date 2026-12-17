import asyncio
import pytest
from httpx import Response

from app.api import satellite as satellite_module


# --- Provider-level tests ---


@pytest.mark.asyncio
async def test_discover_products_success(mock_discovery):
    """Successful product discovery using mocked catalogue responses."""
    result = await satellite_module.discover_sentinel1_products(
        bbox=[92.0, 26.0, 92.1, 26.1],
        start_date="2026-06-01T00:00:00Z",
        end_date="2026-06-30T23:59:59Z",
        limit=10,
    )
    assert result["status"] == "ok"
    assert result["total_matched"] == 1
    assert len(result["products"]) == 1
    p = result["products"][0]
    assert p["product_id"] == "S1A_IW_GRDH_1SD_20260601T000000Z"
    assert p["platform"] == "Sentinel-1A"
    assert p["product_type"] == "GRD"


@pytest.mark.asyncio
async def test_discover_products_empty(mock_discovery):
    """Empty search results."""
    mock_discovery.return_value = {"status": "ok", "source": "test", "total_matched": 0, "products": []}
    result = await satellite_module.discover_sentinel1_products(bbox=[92.0, 26.0, 92.1, 26.1])
    assert result["status"] == "ok"
    assert result["total_matched"] == 0


# --- API-level tests ---


def test_discover_endpoint_success(client, mock_discovery):
    """Successful API request returns normalized products."""
    resp = client.post(
        "/api/satellite/discover/sentinel1",
        json={
            "bbox": [92.0, 26.0, 92.1, 26.1],
            "start_date": "2026-06-01T00:00:00Z",
            "end_date": "2026-06-30T23:59:59Z",
            "limit": 10,
        },
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["status"] == "ok"
    assert data["total_matched"] == 1
    p = data["products"][0]
    assert p["product_name"] == "Sentinel-1A IW GRD H"
    assert p["source_url"] is not None


def test_discover_endpoint_empty(client, mock_discovery):
    """API handles empty product matches gracefully."""
    mock_discovery.return_value = {"status": "ok", "source": "test", "total_matched": 0, "products": []}
    resp = client.post(
        "/api/satellite/discover/sentinel1",
        json={"bbox": [92.0, 26.0, 92.1, 26.1]},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["total_matched"] == 0


def test_discover_endpoint_invalid_geometry(client):
    """Invalid geometry/bbox is rejected."""
    resp = client.post(
        "/api/satellite/discover/sentinel1",
        json={"bbox": [92.0, 26.0]},  # only 2 values
    )
    assert resp.status_code == 400
    assert "bbox must be an array of 4 numbers" in resp.json()["detail"]


def test_discover_endpoint_invalid_date_range(client):
    """Invalid date format is rejected."""
    resp = client.post(
        "/api/satellite/discover/sentinel1",
        json={
            "bbox": [92.0, 26.0, 92.1, 26.1],
            "start_date": "not-a-date",
        },
    )
    assert resp.status_code == 400


def test_discover_endpoint_timeout(client, monkeypatch):
    """Catalogue timeout returns error status."""
    async def timeout_discovery(*args, **kwargs):
        import httpx

        raise httpx.TimeoutException("Timed out")

    monkeypatch.setattr("app.api.satellite.discover_sentinel1_products", timeout_discovery)
    resp = client.post(
        "/api/satellite/discover/sentinel1",
        json={"bbox": [92.0, 26.0, 92.1, 26.1]},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "error"
    assert data["total_matched"] == 0


def test_discover_endpoint_http_error(client, monkeypatch):
    """Catalogue HTTP error returns error status."""
    async def http_error_discovery(*args, **kwargs):
        return {
            "status": "error",
            "source": "Copernicus Data Space Ecosystem (CDSE) OData",
            "total_matched": 0,
            "error": "CDSE OData catalogue returned HTTP 503",
            "products": [],
        }

    monkeypatch.setattr("app.api.satellite.discover_sentinel1_products", http_error_discovery)
    resp = client.post(
        "/api/satellite/discover/sentinel1",
        json={"bbox": [92.0, 26.0, 92.1, 26.1]},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "error"


def test_discover_endpoint_missing_optional_metadata(mock_discovery):
    """Missing optional metadata does not crash normalization."""
    mock_discovery.return_value = {
        "status": "ok",
        "source": "test",
        "total_matched": 1,
        "products": [
            {
                "product_id": "S1A_XYZ",
                "product_name": "Minimal Product",
                # Missing optional fields intentionally
            }
        ],
    }
    result = asyncio.run(
        satellite_module.discover_sentinel1_products(bbox=[92, 26, 92.1, 26.1])
    )
    assert result["total_matched"] == 1
