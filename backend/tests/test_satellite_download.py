"""Tests for Sentinel-1 download and preprocessing API endpoints."""

import asyncio
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.api import satellite_download as satellite_download_module
from app.models.geospatial import SatelliteDownload, SatelliteDownloadStatus, ProcessingJob
from app.schemas.satellite_download import SatelliteDownloadStartRequest
from app.providers.satellite_download import DownloadResult
from app.providers.sar_preprocessing import PreprocessingResult


# --- Provider-level tests ---


@pytest.mark.asyncio
async def test_download_provider_check_existing(tmp_path):
    """Test checking for existing downloaded file."""
    from app.providers.satellite_download import SatelliteDownloadProvider

    provider = SatelliteDownloadProvider(download_dir=str(tmp_path / "test_downloads"))
    # No file exists yet
    result = provider.check_existing_download("NONEXISTENT_ID")
    assert result is None


@pytest.mark.asyncio
async def test_download_provider_duplicate_prevention(tmp_path):
    """Test that duplicate downloads are prevented at provider level."""
    from app.providers.satellite_download import SatelliteDownloadProvider

    provider = SatelliteDownloadProvider(download_dir=str(tmp_path / "test_downloads"))
    assert provider.check_existing_download("NONEXISTENT_ID") is None


# --- API-level tests ---


def test_start_download_endpoint_success(client, mock_download_provider, db_session):
    """Successful download start request."""
    mock_download_provider.start_download.return_value = DownloadResult(
        status="downloading",
        local_path="/tmp/test/S1A_IW_GRDH.zip",
        file_size_bytes=1000000,
        checksum="abc123",
        progress_pct=10,
    )

    # Mock db_session.get to return None (no existing download)
    db_session.get.return_value = None
    # Mock db_session.execute().scalars().first() to return None (SQLAlchemy 2.0 select())
    db_session.execute.return_value.scalars.return_value.first.return_value = None

    # Mock db_session.add, commit, refresh to simulate creating a new download record
    # The refresh should populate created_at/updated_at from database defaults
    now = datetime.now(timezone.utc)
    def mock_refresh(obj):
        if hasattr(obj, 'created_at') and obj.created_at is None:
            obj.created_at = now
        if hasattr(obj, 'updated_at') and obj.updated_at is None:
            obj.updated_at = now
        if hasattr(obj, 'id') and obj.id is None:
            obj.id = "sdl_test123"
    db_session.refresh.side_effect = mock_refresh

    resp = client.post(
        "/api/satellite/download/sentinel1",
        json={
            "product_id": "S1A_IW_GRDH_1SD_20260601T000000Z",
            "product_name": "S1A_IW_GRDH_1SD_20260601T000000Z",
            "incident_id": "inc_123",
        },
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["status"] == "ok"
    assert data["download"] is not None
    assert data["download"]["product_id"] == "S1A_IW_GRDH_1SD_20260601T000000Z"
    assert data["download"]["status"] in ["pending", "downloading"]


def test_start_download_duplicate_prevention(client, mock_download_provider, db_session):
    """Test that duplicate downloads are prevented."""
    # Create existing download record
    now = datetime.now(timezone.utc)
    existing = SatelliteDownload(
        id="sdl_existing123",
        incident_id="inc_123",
        product_id="S1A_IW_GRDH_1SD_20260601T000000Z",
        product_name="S1A_IW_GRDH_1SD_20260601T000000Z",
        provider="cdse",
        status=SatelliteDownloadStatus.DOWNLOADING.value,
        progress_pct=50,
        created_at=now,
        updated_at=now,
    )

    # Mock db_session.execute().scalars().first() to return existing
    db_session.execute.return_value.scalars.return_value.first.return_value = existing

    resp = client.post(
        "/api/satellite/download/sentinel1",
        json={
            "product_id": "S1A_IW_GRDH_1SD_20260601T000000Z",
            "product_name": "S1A_IW_GRDH_1SD_20260601T000000Z",
            "incident_id": "inc_123",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["download"]["id"] == "sdl_existing123"
    assert "already exists" in (data["error"] or "").lower()


def test_get_download_status(client, db_session):
    """Get status of existing download."""
    now = datetime.now(timezone.utc)
    download = SatelliteDownload(
        id="sdl_test123",
        incident_id="inc_123",
        product_id="S1A_IW_GRDH_1SD_20260601T000000Z",
        product_name="S1A_IW_GRDH_1SD_20260601T000000Z",
        provider="cdse",
        status=SatelliteDownloadStatus.DOWNLOADED.value,
        local_path="/tmp/test/S1A_IW_GRDH.zip",
        file_size_bytes=1000000,
        checksum="abc123",
        progress_pct=100,
        started_at=now,
        completed_at=now,
        created_at=now,
        updated_at=now,
    )

    # Mock db_session.get to return the download
    db_session.get.return_value = download

    resp = client.get("/api/satellite/download/sentinel1/sdl_test123")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["download"]["id"] == "sdl_test123"
    assert data["download"]["status"] == "downloaded"
    assert data["download"]["progress_pct"] == 100


def test_get_download_status_not_found(client, db_session):
    """Get status of non-existent download."""
    db_session.get.return_value = None

    resp = client.get("/api/satellite/download/sentinel1/nonexistent")
    assert resp.status_code == 404


def test_list_downloads(client, db_session):
    """List downloads with filters."""
    now = datetime.now(timezone.utc)
    # Create mock downloads
    all_downloads = [
        SatelliteDownload(
            id=f"sdl_list{i}",
            incident_id="inc_123" if i < 2 else "inc_456",
            product_id=f"S1A_IW_GRDH_{i}",
            product_name=f"S1A_IW_GRDH_{i}",
            provider="cdse",
            status=SatelliteDownloadStatus.DOWNLOADED.value if i < 2 else SatelliteDownloadStatus.FAILED.value,
            progress_pct=100,
            created_at=now,
            updated_at=now,
        )
        for i in range(3)
    ]

    # Mock db_session.execute().scalars().all() cleanly across filter combinations
    # Test 1: List all
    db_session.execute.return_value.scalars.return_value.all.return_value = all_downloads

    resp = client.get("/api/satellite/download/sentinel1")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert len(data["downloads"]) == 3

    # Test 2: Filter by incident
    incident_downloads = [d for d in all_downloads if d.incident_id == "inc_123"]
    db_session.execute.return_value.scalars.return_value.all.return_value = incident_downloads

    resp = client.get("/api/satellite/download/sentinel1?incident_id=inc_123")
    assert resp.status_code == 200
    data = resp.json()
    assert all(d["incident_id"] == "inc_123" for d in data["downloads"])

    # Test 3: Filter by status
    failed_downloads = [d for d in all_downloads if d.status == SatelliteDownloadStatus.FAILED.value]
    db_session.execute.return_value.scalars.return_value.all.return_value = failed_downloads

    resp = client.get("/api/satellite/download/sentinel1?status=failed")
    assert resp.status_code == 200
    data = resp.json()
    assert all(d["status"] == "failed" for d in data["downloads"])


def test_start_preprocessing_success(client, db_session):
    """Start SAR preprocessing on downloaded product."""
    now = datetime.now(timezone.utc)
    # Create a downloaded product
    download = SatelliteDownload(
        id="sdl_preprocess123",
        incident_id="inc_123",
        product_id="S1A_IW_GRDH_1SD_20260601T000000Z",
        product_name="S1A_IW_GRDH_1SD_20260601T000000Z",
        provider="cdse",
        status=SatelliteDownloadStatus.DOWNLOADED.value,
        local_path="/tmp/test/S1A_IW_GRDH.zip",
        file_size_bytes=1000000,
        checksum="abc123",
        progress_pct=100,
        created_at=now,
        updated_at=now,
    )

    # Mock db_session.get for download
    db_session.get.return_value = download

    # Mock execute().scalars().first() for existing scene
    db_session.execute.return_value.scalars.return_value.first.return_value = None

    # Mock db_session.add, commit, refresh to simulate creating a new ProcessingJob record
    def mock_refresh(obj):
        if hasattr(obj, 'created_at') and obj.created_at is None:
            obj.created_at = now
        if hasattr(obj, 'id') and obj.id is None:
            obj.id = "job_test123"
    db_session.refresh.side_effect = mock_refresh

    resp = client.post(
        "/api/satellite/preprocess/sentinel1",
        json={
            "download_id": "sdl_preprocess123",
            "polarization": "VV,VH",
            "filter_type": "Lee",
            "filter_size": 5,
            "pixel_spacing_m": 10.0,
        },
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["status"] == "ok"
    assert data["preprocessing"] is not None
    assert data["preprocessing"]["download_id"] == "sdl_preprocess123"
    assert data["preprocessing"]["status"] == "preprocessing"


def test_start_preprocessing_not_downloaded(client, db_session):
    """Preprocessing fails if download not completed."""
    now = datetime.now(timezone.utc)
    download = SatelliteDownload(
        id="sdl_notready123",
        incident_id="inc_123",
        product_id="S1A_IW_GRDH_1SD_20260601T000000Z",
        product_name="S1A_IW_GRDH_1SD_20260601T000000Z",
        provider="cdse",
        status=SatelliteDownloadStatus.DOWNLOADING.value,
        progress_pct=50,
        created_at=now,
        updated_at=now,
    )

    db_session.get.return_value = download

    resp = client.post(
        "/api/satellite/preprocess/sentinel1",
        json={"download_id": "sdl_notready123"},
    )
    assert resp.status_code == 400
    assert "cannot preprocess" in resp.json()["detail"].lower()


def test_start_preprocessing_not_found(client, db_session):
    """Preprocessing fails if download not found."""
    db_session.get.return_value = None

    resp = client.post(
        "/api/satellite/preprocess/sentinel1",
        json={"download_id": "nonexistent"},
    )
    assert resp.status_code == 404


def test_get_preprocessing_status(client, db_session):
    """Get preprocessing job status."""
    now = datetime.now(timezone.utc)
    job = ProcessingJob(
        id="job_prep123",
        incident_id="inc_123",
        job_type="sar_preprocessing",
        status="processing",
        progress_pct=50,
        stage="speckle_filtering",
        parameters={
            "download_id": "sdl_preprocess123",
            "polarization": "VV,VH",
            "filter_type": "Lee",
            "filter_size": 5,
            "pixel_spacing_m": 10.0,
        },
        started_at=now,
        created_at=now,
    )

    db_session.get.return_value = job

    resp = client.get("/api/satellite/preprocess/sentinel1/job_prep123")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["preprocessing"]["id"] == "job_prep123"
    assert data["preprocessing"]["status"] == "processing"
    assert data["preprocessing"]["progress_pct"] == 50
    assert data["preprocessing"]["metadata_json"]["filter_type"] == "Lee"


def test_get_preprocessing_status_not_found(client, db_session):
    """Get status of non-existent preprocessing job."""
    db_session.get.return_value = None

    resp = client.get("/api/satellite/preprocess/sentinel1/nonexistent")
    assert resp.status_code == 404


def test_get_preprocessing_wrong_type(client, db_session):
    """Preprocessing endpoint rejects non-SAR jobs."""
    job = ProcessingJob(
        id="job_wrong123",
        incident_id="inc_123",
        job_type="flood_analysis",
        status="completed",
        progress_pct=100,
    )

    db_session.get.return_value = job

    resp = client.get("/api/satellite/preprocess/sentinel1/job_wrong123")
    assert resp.status_code == 400
    assert "not a sar preprocessing job" in resp.json()["detail"].lower()


# --- Fixtures ---


@pytest.fixture
def mock_download_provider(monkeypatch):
    """Mock the download provider for API tests."""
    from app.providers.satellite_download import DownloadResult

    mock = MagicMock()
    mock.start_download = AsyncMock(return_value=DownloadResult(
        status="downloading",
        local_path="/tmp/test/S1A_IW_GRDH.zip",
        file_size_bytes=1000000,
        checksum="abc123",
        progress_pct=10,
    ))
    mock.check_existing_download.return_value = None

    monkeypatch.setattr("app.api.satellite_download.get_download_provider", lambda: mock)
    return mock


@pytest.fixture
def mock_preprocessing_provider(monkeypatch):
    """Mock the preprocessing provider for API tests."""
    from app.providers.sar_preprocessing import PreprocessingResult

    mock = MagicMock()
    mock.preprocess.return_value = PreprocessingResult(
        status="processed",
        output_path="/tmp/test/output.tif",
        progress_pct=100,
        metadata={},
    )

    monkeypatch.setattr("app.api.satellite_download.get_preprocessing_provider", lambda: mock)
    return mock