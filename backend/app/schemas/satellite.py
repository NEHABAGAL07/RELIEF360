from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class SatelliteDiscoveryRequest(BaseModel):
    bbox: Optional[List[float]] = Field(default=None, description="Bounding box as [minx, miny, maxx, maxy]")
    start_date: Optional[str] = Field(default=None, description="ISO 8601 start date (e.g. 2026-06-01T00:00:00Z)")
    end_date: Optional[str] = Field(default=None, description="ISO 8601 end date (e.g. 2026-06-15T23:59:59Z)")
    limit: int = Field(default=10, ge=1, le=50, description="Maximum number of results")
    orbit_direction: Optional[str] = Field(default=None, description="ASCENDING or DESCENDING")
    polarisation: Optional[str] = Field(default=None, description="e.g. VV, VH")
    sensor_mode: Optional[str] = Field(default=None, description="e.g. IW, EW")


class SatelliteProductOut(BaseModel):
    product_id: Optional[str] = None
    product_name: Optional[str] = None
    platform: Optional[str] = None
    product_type: Optional[str] = None
    sensor_mode: Optional[str] = None
    polarisation: Optional[str] = None
    orbit_direction: Optional[str] = None
    relative_orbit: Optional[int] = None
    acquisition_start: Optional[str] = None
    acquisition_end: Optional[str] = None
    product_size_mb: Optional[float] = None
    online_availability: Optional[bool] = None
    footprint_wkt: Optional[str] = None
    source_url: Optional[str] = None
    provenance: Optional[Dict[str, Any]] = None


class SatelliteDiscoveryResponse(BaseModel):
    status: str
    source: str
    total_matched: int = 0
    products: List[SatelliteProductOut] = []
    error: Optional[str] = None


class ScenePersistRequest(BaseModel):
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    role: str = Field(default="post_event", pattern="^(pre_event|post_event)$")
    limit: int = Field(default=10, ge=1, le=50)
    orbit_direction: Optional[str] = None


class SatelliteSceneOut(BaseModel):
    id: str
    incident_id: str
    provider: str
    scene_id: str
    sensor: str
    role: str
    acquisition_time: Optional[datetime] = None
    relative_orbit: Optional[int] = None
    polarization: Optional[str] = None
    product_type: Optional[str] = None
    sensor_mode: Optional[str] = None
    orbit_direction: Optional[str] = None
    online_availability: Optional[bool] = None
    download_status: str
    local_path: Optional[str] = None
    product_size_mb: Optional[float] = None
    asset_url: Optional[str] = None
    is_demo: bool
    data_role: str
    created_at: datetime

    model_config = {"from_attributes": True}


class FloodAnalyzeRequest(BaseModel):
    mode: str = Field(
        default="auto",
        pattern="^(auto|local_sar_geotiff|geojson_submission|cdse_product)$",
    )
    post_raster_path: Optional[str] = None
    pre_raster_path: Optional[str] = None
    permanent_water_mask_path: Optional[str] = None
    scene_id: Optional[str] = None
    threshold_db: Optional[float] = Field(default=None, ge=-35.0, le=0.0)
    delta_db: float = Field(default=-2.5, ge=-20.0, le=0.0)
    min_polygon_area_km2: float = Field(default=0.005, ge=0.0, le=100.0)
    source_data: Optional[str] = None
    acquisition_date: Optional[datetime] = None
    pipeline_version: str = Field(default="sar-otsu-v1")
    geojson_features: Optional[List[Dict[str, Any]]] = None
    confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)


class ValidationRunCreate(BaseModel):
    flood_result_id: Optional[str] = None
    reference_product_name: str = Field(..., min_length=2, max_length=255)
    reference_source_url: Optional[str] = None
    reference_geojson: Dict[str, Any]
    notes: Optional[str] = None
