import os
import sys
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from httpx import Response

# Ensure backend/ is on sys.path
BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

# Import app modules
from app.main import app  # noqa: E402
from app.core.database import get_db  # noqa: E402
from app.core.security import UserRole, get_current_role  # noqa: E402

# Override auth to allow operator role
from app.core.security import UserRole as UR
app.dependency_overrides[get_current_role] = lambda: UR.OPERATOR

# Create mock database session
mock_db = MagicMock()

# Override database dependency with mock
def override_get_db():
    yield mock_db

app.dependency_overrides[get_db] = override_get_db

# Patch check_database_status at module level to avoid connection attempts during tests
import app.core.database as database_module
database_module.check_database_status = lambda: {"connected": True, "error": None, "postgis": True, "postgis_version": "3.4", "pgvector": True}

# Patch SessionLocal to return mock session (avoids real DB connection in lifespan)
database_module.SessionLocal = lambda: mock_db


@pytest.fixture
def client():
    from app.main import app as real_app
    with TestClient(real_app) as c:
        yield c


@pytest.fixture
def db_session():
    """Provide a mocked database session for tests."""
    yield mock_db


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
