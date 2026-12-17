"""Sentinel-1 Product Download Provider.

Handles download lifecycle management for Sentinel-1 products from CDSE.
Integrates with CDSE authentication and provides state machine for download tracking.
"""

import hashlib
import os
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional
import httpx

from app.core.config import get_settings
from app.providers.cdse_auth import get_cdse_auth, CDSEToken


@dataclass
class DownloadResult:
    """Result of a download operation."""
    status: str  # downloading, downloaded, failed
    local_path: Optional[str] = None
    file_size_bytes: Optional[int] = None
    checksum: Optional[str] = None
    error: Optional[str] = None
    progress_pct: int = 0


class SatelliteDownloadProvider:
    """Manages Sentinel-1 product downloads from CDSE.

    Download lifecycle:
    DISCOVERED -> PENDING -> DOWNLOADING -> DOWNLOADED -> PREPROCESSING -> PROCESSED
                                    -> FAILED (at any stage)
    """

    def __init__(self, download_dir: Optional[str] = None):
        self.settings = get_settings()
        self.auth = get_cdse_auth()
        self.download_dir = download_dir or os.path.join(os.getcwd(), "data", "satellite_downloads")
        os.makedirs(self.download_dir, exist_ok=True)

    def _get_product_download_url(self, product_id: str) -> str:
        """Get the CDSE product download URL."""
        base = self.settings.cdse_odata_url.rstrip("/")
        return f"{base}/Products({product_id})/\$value"

    async def _download_with_progress(
        self,
        url: str,
        local_path: str,
        auth_header: str,
        progress_callback: Optional[callable] = None,
    ) -> DownloadResult:
        """Download a file with progress tracking."""
        temp_path = local_path + ".part"

        try:
            async with httpx.AsyncClient(timeout=300.0, headers={"Authorization": auth_header}) as client:
                async with client.stream("GET", url) as resp:
                    if resp.status_code != 200:
                        return DownloadResult(
                            status="failed",
                            error=f"CDSE download returned HTTP {resp.status_code}",
                        )

                    total_size = int(resp.headers.get("Content-Length", 0))
                    downloaded = 0

                    with open(temp_path, "wb") as f:
                        async for chunk in resp.aiter_bytes(chunk_size=8192):
                            f.write(chunk)
                            downloaded += len(chunk)
                            if progress_callback and total_size > 0:
                                progress = int((downloaded / total_size) * 100)
                                progress_callback(progress)

            # Verify file exists and has content
            if not os.path.exists(temp_path) or os.path.getsize(temp_path) == 0:
                return DownloadResult(
                    status="failed",
                    error="Downloaded file is empty or missing",
                )

            # Calculate checksum
            checksum = self._calculate_checksum(temp_path)
            file_size = os.path.getsize(temp_path)

            # Move to final location
            os.rename(temp_path, local_path)

            return DownloadResult(
                status="downloaded",
                local_path=local_path,
                file_size_bytes=file_size,
                checksum=checksum,
                progress_pct=100,
            )

        except httpx.TimeoutException:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            return DownloadResult(
                status="failed",
                error="Download timed out",
            )
        except Exception as exc:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            return DownloadResult(
                status="failed",
                error=f"Download failed: {exc}",
            )

    def _calculate_checksum(self, file_path: str, algorithm: str = "sha256") -> str:
        """Calculate file checksum."""
        hash_obj = hashlib.new(algorithm)
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                hash_obj.update(chunk)
        return hash_obj.hexdigest()

    def _get_local_path(self, product_id: str, product_name: Optional[str] = None) -> str:
        """Generate local file path for a product."""
        # Use product_id as base, sanitize for filesystem
        safe_id = product_id.replace("/", "_").replace(":", "_")
        ext = ".zip"  # Sentinel-1 products are typically ZIP
        if product_name and product_name.endswith(".zip"):
            ext = ".zip"
        filename = f"{safe_id}{ext}"
        return os.path.join(self.download_dir, filename)

    async def start_download(
        self,
        product_id: str,
        product_name: Optional[str] = None,
        progress_callback: Optional[callable] = None,
    ) -> DownloadResult:
        """Start downloading a Sentinel-1 product.

        Args:
            product_id: CDSE product ID
            product_name: Optional product name for file naming
            progress_callback: Optional callback(progress_pct) for progress updates

        Returns:
            DownloadResult with status and metadata
        """
        # Get auth token
        auth_header = await self.auth.get_auth_header()
        if not auth_header:
            return DownloadResult(
                status="failed",
                error="CDSE authentication not configured or failed",
            )

        # Prepare download
        local_path = self._get_local_path(product_id, product_name)
        download_url = self._get_product_download_url(product_id)

        # Check if already downloaded
        if os.path.exists(local_path):
            file_size = os.path.getsize(local_path)
            checksum = self._calculate_checksum(local_path)
            return DownloadResult(
                status="downloaded",
                local_path=local_path,
                file_size_bytes=file_size,
                checksum=checksum,
                progress_pct=100,
            )

        # Start download
        return await self._download_with_progress(
            url=download_url,
            local_path=local_path,
            auth_header=auth_header,
            progress_callback=progress_callback,
        )

    def check_existing_download(self, product_id: str) -> Optional[DownloadResult]:
        """Check if product is already downloaded locally."""
        local_path = self._get_local_path(product_id)
        if os.path.exists(local_path):
            file_size = os.path.getsize(local_path)
            checksum = self._calculate_checksum(local_path)
            return DownloadResult(
                status="downloaded",
                local_path=local_path,
                file_size_bytes=file_size,
                checksum=checksum,
                progress_pct=100,
            )
        return None


# Global provider instance
_download_provider: Optional[SatelliteDownloadProvider] = None


def get_download_provider() -> SatelliteDownloadProvider:
    """Get or create global download provider."""
    global _download_provider
    if _download_provider is None:
        _download_provider = SatelliteDownloadProvider()
    return _download_provider