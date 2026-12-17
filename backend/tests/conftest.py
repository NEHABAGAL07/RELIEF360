import os
import sys
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from httpx import Response

# Ensure backend/ is on sys.path
BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.main import app  # noqa: E402
from app.core.security import UserRole, get_current_role  # noqa: E402

# Override auth to allow operator role
def operator_override():
    return UserRole.OPERATOR

from app.core.security import UserRole as UR
app.dependency_overrides[get_current_role] = lambda: UR.OPERATOR


@pytest.fixture
def client():
    from app.main import app as real_app
    # FastAPI TestClient requires starlette version compatibility
    with TestClient(real_app) as c:
        yield c


@pytest.fixture
def mock_discovery():
    """Mock the satellite discovery function used by the API endpoint.

    The endpoint calls ``discover_sentinel1_products`` imported into the
    ``app.api.satellite`` module namespace, so patching the provider module
    attribute alone does not intercept the endpoint call.
    """
    from app.api import satellite
    mock = AsyncMock()
    mock.return_value = {
        "status": "ok",
        "source": "Copernicus Data Space Ecosystem (CDSE) OData",
        "total_matched": 1,
        "products": [
            {
                "product_id": "S1A_IW_GRDH_1SD_20260601T000000Z",
                "product_name": "Sentinel-1A IW GRD H",
                "platform": "Sentinel-1A",
                "product_type": "GRD",
                "sensor_mode": "IW",
                "polarisation": "VV,VH",
                "orbit_direction": "DESCENDING",
                "acquisition_start": "2026-06-01T00:00:00Z",
                "acquisition_end": "2026-06-01T00:04:00Z",
                "product_size_mb": 250.0,
                "online_availability": True,
                "footprint_wkt": "POLYGON((92.0 26.0, 92.1 26.0, 92.1 26.1, 92.0 26.1, 92.0 26.0))",
                "source_url": "https://catalogue.dataspace.copernicus.eu/odata/v1/Products(S1A_IW_GRDH_1SD_20260601T000000Z)/$value",
            }
        ],
    }
    mock.side_effect = None
    with patch("app.api.satellite.discover_sentinel1_products", new=mock):
        yield mock
