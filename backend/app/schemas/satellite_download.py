"""Pydantic schemas for satellite download and preprocessing API."""

from typing import List, Optional
from pydantic import BaseModel, Field


class SatelliteDownloadStartRequest(BaseModel):
    product_id: str = Field(..., description="CDSE product ID to download")
    product_name: Optional[str] = Field(default=None, description="Optional product name")
    incident_id: Optional[str] = Field(default=None, description="Associate with incident")


class SatelliteDownloadOut(BaseModel):
    id: str
    incident_id: Optional[str] = None
    scene_id: Optional[str] = None
    product_id: str
    product_name: Optional[str] = None
    provider: str
    status: str
    local_path: Optional[str] = None
    file_size_bytes: Optional[int] = None
    checksum: Optional[str] = None
    error_message: Optional[str] = None
    progress_pct: int
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    created_at: str
    updated_at: str
    metadata_json: Optional[dict] = None


class SatelliteDownloadResponse(BaseModel):
    status: str
    download: Optional[SatelliteDownloadOut] = None
    error: Optional[str] = None


class SatelliteDownloadListResponse(BaseModel):
    status: str
    downloads: List[SatelliteDownloadOut] = []
    error: Optional[str] = None


class SARPreprocessingRequest(BaseModel):
    download_id: str = Field(..., description="Satellite download ID to preprocess")
    polarization: str = Field(default="VV,VH", description="Polarization bands")
    filter_type: str = Field(default="Lee", description="Speckle filter type (Lee, Frost, Gamma MAP)")
    filter_size: int = Field(default=5, ge=3, le=15, description="Filter kernel size (odd)")
    pixel_spacing_m: float = Field(default=10.0, gt=0, le=100, description="Output pixel spacing in meters")


class SARPreprocessingOut(BaseModel):
    id: str
    download_id: str
    status: str
    output_path: Optional[str] = None
    error_message: Optional[str] = None
    progress_pct: int
    metadata_json: Optional[dict] = None
    created_at: str
    completed_at: Optional[str] = None


class SARPreprocessingResponse(BaseModel):
    status: str
    preprocessing: Optional[SARPreprocessingOut] = None
    error: Optional[str] = None