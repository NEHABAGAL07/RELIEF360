from typing import List, Optional
from pydantic import BaseModel, Field


class SatelliteDiscoveryRequest(BaseModel):
    bbox: Optional[List[float]] = Field(default=None, description="Bounding box as [minx, miny, maxx, maxy]")
    start_date: Optional[str] = Field(default=None, description="ISO 8601 start date (e.g. 2026-06-01T00:00:00Z)")
    end_date: Optional[str] = Field(default=None, description="ISO 8601 end date (e.g. 2026-06-15T23:59:59Z)")
    limit: int = Field(default=10, ge=1, le=50, description="Maximum number of results")


class SatelliteProductOut(BaseModel):
    product_id: Optional[str] = None
    product_name: Optional[str] = None
    platform: Optional[str] = None
    product_type: Optional[str] = None
    sensor_mode: Optional[str] = None
    polarisation: Optional[str] = None
    orbit_direction: Optional[str] = None
    acquisition_start: Optional[str] = None
    acquisition_end: Optional[str] = None
    product_size_mb: Optional[float] = None
    online_availability: Optional[bool] = None
    footprint_wkt: Optional[str] = None
    source_url: Optional[str] = None


class SatelliteDiscoveryResponse(BaseModel):
    status: str
    source: str
    total_matched: int = 0
    products: List[SatelliteProductOut] = []
    error: Optional[str] = None
