"""Amazon S3 object storage service for satellite imagery, SAR outputs, and reports."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import logging
import mimetypes
from pathlib import Path
from typing import Any, Dict, Optional

from app.core.config import Settings, get_settings

logger = logging.getLogger("relief360.s3")

ALLOWED_ASSET_EXTENSIONS = {
    ".zip",
    ".safe",
    ".tif",
    ".tiff",
    ".geotiff",
    ".pdf",
    ".json",
    ".geojson",
    ".png",
    ".jpg",
    ".jpeg",
}


class S3StorageError(ValueError):
    """Raised when an asset fails S3 validation or upload."""


def _compute_sha256(file_path: Path) -> str:
    h = hashlib.sha256()
    with file_path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


class S3StorageService:
    """Thin wrapper around boto3 S3 for validated uploads and presigned access."""

    def __init__(self, settings: Optional[Settings] = None, client: Any = None):
        self.settings = settings or get_settings()
        self._client = client

    @property
    def enabled(self) -> bool:
        return bool(self.settings.s3_enabled and self.settings.s3_bucket_name.strip())

    def _get_client(self):
        if self._client is None:
            import boto3
            from botocore.config import Config

            region = self.settings.aws_region or "ap-south-1"
            self._client = boto3.client(
                "s3",
                region_name=region,
                endpoint_url=f"https://s3.{region}.amazonaws.com",
                config=Config(signature_version="s3v4"),
            )
        return self._client

    def validate_local_asset(self, local_path: str | Path) -> Path:
        """Verify the local file exists, matches allowed asset types, and fits size bounds."""
        path = Path(local_path)
        if not path.is_file():
            raise S3StorageError(f"Asset file does not exist: {path}")
        ext = path.suffix.lower()
        if ext not in ALLOWED_ASSET_EXTENSIONS:
            raise S3StorageError(f"Unsupported asset file extension '{ext}' for S3 upload.")
        size = path.stat().st_size
        if size <= 0:
            raise S3StorageError(f"Asset file is empty: {path}")
        if size > self.settings.max_s3_upload_bytes:
            raise S3StorageError(
                f"Asset file ({size} bytes) exceeds MAX_S3_UPLOAD_BYTES ({self.settings.max_s3_upload_bytes})."
            )
        return path

    def build_object_key(self, incident_id: Optional[str], category: str, filename: str) -> str:
        """Build a normalized S3 key under the configured prefix."""
        prefix = (self.settings.s3_prefix or "resqx").strip("/ ")
        inc_seg = (incident_id or "global").strip("/ ")
        cat_seg = category.strip("/ ")
        safe_name = Path(filename).name.replace(" ", "_")
        return f"{prefix}/incidents/{inc_seg}/{cat_seg}/{safe_name}"

    def upload_asset(
        self,
        local_path: str | Path,
        *,
        incident_id: Optional[str],
        category: str,
        metadata: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """Validate and upload a local asset to S3, returning metadata for PostgreSQL."""
        if not self.enabled:
            raise S3StorageError("S3 storage is disabled or S3_BUCKET_NAME is empty.")

        path = self.validate_local_asset(local_path)
        bucket = self.settings.s3_bucket_name.strip()
        key = self.build_object_key(incident_id, category, path.name)
        size_bytes = path.stat().st_size
        sha256 = _compute_sha256(path)
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"

        extra_args: Dict[str, Any] = {
            "ContentType": content_type,
            "ServerSideEncryption": "AES256",
            "Metadata": {
                "sha256": sha256,
                "incident-id": str(incident_id or "global"),
                "category": category,
                **(metadata or {}),
            },
        }

        client = self._get_client()
        client.upload_file(str(path), bucket, key, ExtraArgs=extra_args)

        return {
            "bucket": bucket,
            "key": key,
            "s3_uri": f"s3://{bucket}/{key}",
            "region": self.settings.aws_region,
            "size_bytes": size_bytes,
            "sha256": sha256,
            "content_type": content_type,
            "uploaded_at": datetime.now(timezone.utc).isoformat(),
        }

    def generate_presigned_get_url(
        self,
        key: str,
        *,
        bucket: Optional[str] = None,
        expires_in: Optional[int] = None,
    ) -> str:
        """Create a time-limited presigned GET URL for authorized API callers."""
        target_bucket = (bucket or self.settings.s3_bucket_name).strip()
        if not target_bucket or not key.strip():
            raise S3StorageError("Bucket and key are required to generate a presigned URL.")
        ttl = max(60, min(int(expires_in or self.settings.s3_presigned_url_expiry_seconds), 86400))
        client = self._get_client()
        return client.generate_presigned_url(
            "get_object",
            Params={"Bucket": target_bucket, "Key": key},
            ExpiresIn=ttl,
        )

