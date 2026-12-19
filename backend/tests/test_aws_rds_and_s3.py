"""Unit tests for AWS RDS TLS config, Secrets Manager resolution, and S3 storage."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient
import pytest

from app.core.config import Settings
from app.core.database import (
    build_engine_connect_args,
    describe_database_target,
    resolve_database_url,
    sanitize_db_error,
)
from app.main import app
from app.services.s3_storage_service import S3StorageError, S3StorageService


def test_build_engine_connect_args_adds_rds_ssl_options():
    cfg = Settings(
        database_url="postgresql+psycopg2://u:p@resqx-db.abc.ap-south-1.rds.amazonaws.com:5432/resqx",
        db_ssl_mode="verify-full",
        db_ssl_root_cert="certs/global-bundle.pem",
        db_connect_timeout=7,
        db_statement_timeout_ms=25000,
    )
    args = build_engine_connect_args(cfg)
    assert args["connect_timeout"] == 7
    assert "-c timezone=utc" in args["options"]
    assert "-c statement_timeout=25000" in args["options"]
    assert args["sslmode"] == "verify-full"
    assert args["sslrootcert"].endswith("global-bundle.pem")


def test_build_engine_connect_args_respects_url_sslmode_without_duplicating():
    cfg = Settings(
        database_url="postgresql+psycopg2://u:p@localhost:5432/resqx?sslmode=require",
        db_ssl_mode="verify-full",
    )
    args = build_engine_connect_args(cfg)
    assert "sslmode" not in args


def test_production_security_warns_when_rds_lacks_ssl():
    cfg = Settings(
        app_env="production",
        secret_key="a" * 32,
        database_url="postgresql+psycopg2://resqx_app:strong@resqx-db.abc.ap-south-1.rds.amazonaws.com:5432/resqx",
        auth_required=True,
        operator_api_token="op-token-secret",
        db_ssl_mode="",
    )
    issues = cfg.validate_production_security()
    assert any("TLS" in item for item in issues)


def test_resolve_database_url_from_secrets_manager_never_logs_credentials():
    cfg = Settings(
        aws_region="ap-south-1",
        aws_secrets_manager_secret_id="resqx/prod/db",
    )
    fake_client = MagicMock()
    fake_client.get_secret_value.return_value = {
        "SecretString": json.dumps(
            {
                "username": "resqx_app",
                "password": "p@ss/word#123",
                "host": "resqx-db.xyz.ap-south-1.rds.amazonaws.com",
                "port": 5432,
                "dbname": "resqx",
            }
        )
    }
    with patch("boto3.client", return_value=fake_client):
        url = resolve_database_url(cfg)
    assert url == (
        "postgresql+psycopg2://resqx_app:p%40ss%2Fword%23123@"
        "resqx-db.xyz.ap-south-1.rds.amazonaws.com:5432/resqx"
    )
    assert "***" in sanitize_db_error(f"connection error for {url}")


def test_s3_storage_service_validates_uploads_and_presigns(tmp_path: Path):
    good_file = tmp_path / "scene_01.tif"
    good_file.write_bytes(b"II*\x00fake-geotiff-header")

    bad_file = tmp_path / "script.exe"
    bad_file.write_bytes(b"MZ")

    fake_s3 = MagicMock()
    fake_s3.generate_presigned_url.return_value = "https://resqx-assets.s3.ap-south-1.amazonaws.com/signed"

    cfg = Settings(
        aws_region="ap-south-1",
        s3_enabled=True,
        s3_bucket_name="resqx-assets-test",
        s3_prefix="resqx",
        s3_presigned_url_expiry_seconds=600,
    )
    svc = S3StorageService(settings=cfg, client=fake_s3)

    with pytest.raises(S3StorageError):
        svc.validate_local_asset(bad_file)

    meta = svc.upload_asset(good_file, incident_id="inc_01", category="sar_processed")
    assert meta["bucket"] == "resqx-assets-test"
    assert meta["key"] == "resqx/incidents/inc_01/sar_processed/scene_01.tif"
    assert meta["s3_uri"] == "s3://resqx-assets-test/resqx/incidents/inc_01/sar_processed/scene_01.tif"
    assert meta["size_bytes"] == len(b"II*\x00fake-geotiff-header")
    assert len(meta["sha256"]) == 64
    fake_s3.upload_file.assert_called_once()

    signed = svc.generate_presigned_get_url(meta["key"])
    assert signed.startswith("https://")
    fake_s3.generate_presigned_url.assert_called_once_with(
        "get_object",
        Params={"Bucket": "resqx-assets-test", "Key": meta["key"]},
        ExpiresIn=600,
    )


def test_presigned_download_endpoint_requires_operator_and_returns_url():
    fake_row = SimpleNamespace(
        id="sdl_1",
        metadata_json={
            "s3": {
                "bucket": "resqx-assets-test",
                "key": "resqx/incidents/inc_1/satellite_raw/prod.zip",
                "s3_uri": "s3://resqx-assets-test/resqx/incidents/inc_1/satellite_raw/prod.zip",
            }
        },
    )
    fake_db = MagicMock()
    fake_db.get.return_value = fake_row

    from app.core.database import get_db
    from app.core.security import UserRole, get_current_role

    app.dependency_overrides[get_db] = lambda: fake_db
    app.dependency_overrides[get_current_role] = lambda: UserRole.VIEWER
    try:
        client = TestClient(app)
        denied = client.get("/api/satellite/download/sentinel1/sdl_1/presigned-url")
        assert denied.status_code == 403

        app.dependency_overrides[get_current_role] = lambda: UserRole.OPERATOR
        with patch.object(
            S3StorageService,
            "generate_presigned_get_url",
            return_value="https://example-presigned.local/object",
        ):
            ok = client.get("/api/satellite/download/sentinel1/sdl_1/presigned-url")
        assert ok.status_code == 200
        body = ok.json()
        assert body["status"] == "ok"
        assert body["presigned_url"] == "https://example-presigned.local/object"
    finally:
        app.dependency_overrides.clear()


def test_rds_primary_target_blocks_accidental_localhost_and_reports_target():
    for bad_host in ("localhost", "127.0.0.1", "db"):
        cfg_bad = Settings(
            db_primary_target="rds",
            database_url=f"postgresql+psycopg2://u:p@{bad_host}:5432/relief360",
        )
        with pytest.raises(RuntimeError, match="Refusing local PostgreSQL"):
            resolve_database_url(cfg_bad)

    cfg_empty_rds = Settings(db_primary_target="rds", database_url="")
    unconfigured = resolve_database_url(cfg_empty_rds)
    assert "localhost" not in unconfigured
    assert describe_database_target(unconfigured)["target_backend"] == "unconfigured"

    cfg_local = Settings(db_primary_target="local", database_url="")
    local_url = resolve_database_url(cfg_local)
    assert "@localhost:5432/relief360" in local_url
    assert describe_database_target(local_url)["target_backend"] == "local"

    rds_info = describe_database_target(
        "postgresql+psycopg2://resqx_admin:secret@resqx-db.abc.ap-south-1.rds.amazonaws.com:5432/resqx"
    )
    assert rds_info == {
        "target_backend": "aws_rds",
        "database_host": "resqx-db.abc.ap-south-1.rds.amazonaws.com",
        "database_name": "resqx",
    }
