from datetime import datetime
from enum import Enum
from typing import Optional
from geoalchemy2 import Geometry
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.incident import new_id, utcnow


class SatelliteScene(Base):
    __tablename__ = "satellite_scenes"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("scn"))
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider: Mapped[str] = mapped_column(String(64), nullable=False, default="cdse")
    scene_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    sensor: Mapped[str] = mapped_column(String(64), nullable=False)  # Sentinel-1 | Sentinel-2
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="post_event")  # pre_event | post_event
    acquisition_time: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    relative_orbit: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    polarization: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    cloud_cover_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    bbox_geom: Mapped[Optional[object]] = mapped_column(
        Geometry(geometry_type="POLYGON", srid=4326, spatial_index=True), nullable=True
    )
    asset_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    product_type: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    sensor_mode: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    orbit_direction: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    online_availability: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    download_status: Mapped[str] = mapped_column(String(32), nullable=False, default="discovered")
    local_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    product_size_mb: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    metadata_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    data_role: Mapped[str] = mapped_column(String(32), nullable=False, default="satellite_observed")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class ProcessingJob(Base):
    __tablename__ = "processing_jobs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("job"))
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    job_type: Mapped[str] = mapped_column(String(64), nullable=False)  # flood_analysis | osm_ingest | connectivity | validation
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued", index=True)
    progress_pct: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    stage: Mapped[str] = mapped_column(String(128), nullable=False, default="queued")
    parameters: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    result_summary: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    pipeline_version: Mapped[str] = mapped_column(String(64), nullable=False, default="0.1.0")
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class FloodResult(Base):
    __tablename__ = "flood_results"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("fld"))
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    job_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    source_data: Mapped[str] = mapped_column(String(255), nullable=False)
    acquisition_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    processing_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="completed")
    pipeline_version: Mapped[str] = mapped_column(String(64), nullable=False, default="flood-seg-v0.1")
    processing_method: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    total_area_km2: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    methodology: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    limitations: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    uncertainty_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    provenance: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    data_role: Mapped[str] = mapped_column(String(32), nullable=False, default="model_estimate")


class FloodPolygon(Base):
    __tablename__ = "flood_polygons"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("fpoly"))
    flood_result_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("flood_results.id", ondelete="CASCADE"), nullable=False, index=True
    )
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    geom: Mapped[object] = mapped_column(
        Geometry(geometry_type="MULTIPOLYGON", srid=4326, spatial_index=True), nullable=False
    )
    area_km2: Mapped[float] = mapped_column(Float, nullable=False)
    severity_class: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)  # low | moderate | high | critical
    confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    source_data: Mapped[str] = mapped_column(String(255), nullable=False)
    processing_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    pipeline_version: Mapped[str] = mapped_column(String(64), nullable=False, default="flood-seg-v0.1")
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    data_role: Mapped[str] = mapped_column(String(32), nullable=False, default="model_estimate")


class InfrastructureAsset(Base):
    __tablename__ = "infrastructure_assets"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("inf"))
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    asset_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)  # building | hospital | shelter | bridge | power | water
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    osm_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    geom: Mapped[object] = mapped_column(
        Geometry(geometry_type="GEOMETRY", srid=4326, spatial_index=True), nullable=False
    )
    exposure_status: Mapped[str] = mapped_column(String(32), nullable=False, default="not_analyzed")  # not_analyzed | unexposed | potentially_exposed
    field_damage_status: Mapped[str] = mapped_column(String(32), nullable=False, default="unconfirmed")  # unconfirmed | intact | damaged | destroyed
    operational_status: Mapped[str] = mapped_column(String(32), nullable=False, default="unknown")
    confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    source_data: Mapped[str] = mapped_column(String(255), nullable=False, default="OpenStreetMap (ODbL)")
    attributes: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class Settlement(Base):
    __tablename__ = "settlements"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("stl"))
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    settlement_type: Mapped[str] = mapped_column(String(64), nullable=False, default="village")
    osm_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    geom: Mapped[object] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326, spatial_index=True), nullable=False
    )
    boundary_geom: Mapped[Optional[object]] = mapped_column(
        Geometry(geometry_type="MULTIPOLYGON", srid=4326, spatial_index=True), nullable=True
    )
    exposure_status: Mapped[str] = mapped_column(String(32), nullable=False, default="not_analyzed")
    isolation_status: Mapped[str] = mapped_column(String(32), nullable=False, default="not_analyzed")  # not_analyzed | connected | isolated
    population_estimate: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    population_methodology: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    priority_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    source_data: Mapped[str] = mapped_column(String(255), nullable=False, default="OpenStreetMap (ODbL)")
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class PopulationExposure(Base):
    __tablename__ = "population_exposures"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("pop"))
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="unavailable")  # unavailable | completed
    total_exposed: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    uncertainty_low: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    uncertainty_high: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    dataset_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    dataset_license: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    spatial_resolution_m: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    dataset_date: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    methodology: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    uncertainty_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    source_data: Mapped[str] = mapped_column(String(255), nullable=False, default="Unavailable")
    pipeline_version: Mapped[str] = mapped_column(String(64), nullable=False, default="pop-exp-v0.1")
    processing_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    data_role: Mapped[str] = mapped_column(String(32), nullable=False, default="model_estimate")


class RoadSegment(Base):
    __tablename__ = "road_segments"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("rd"))
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    osm_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    highway_type: Mapped[str] = mapped_column(String(64), nullable=False, default="unclassified")
    geom: Mapped[object] = mapped_column(
        Geometry(geometry_type="LINESTRING", srid=4326, spatial_index=True), nullable=False
    )
    u_node: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    v_node: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    length_m: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    max_speed_kmh: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    is_bridge: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    flood_exposed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    operational_status: Mapped[str] = mapped_column(String(32), nullable=False, default="open")  # open | blocked | destroyed | unknown
    source_data: Mapped[str] = mapped_column(String(255), nullable=False, default="OpenStreetMap (ODbL)")
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class ValidationRun(Base):
    """
    Strictly isolated validation table for comparing model flood results against
    published reference delineation/damage products (e.g., Copernicus EMS EMSR927).
    Reference products here MUST NEVER be read by model training or inference pipelines.
    """
    __tablename__ = "validation_runs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("val"))
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    flood_result_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    reference_product_name: Mapped[str] = mapped_column(String(255), nullable=False)
    reference_source_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    data_role: Mapped[str] = mapped_column(String(32), nullable=False, default="validation_reference")
    iou: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    f1_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    precision: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    recall: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    pipeline_version: Mapped[str] = mapped_column(String(64), nullable=False, default="val-v0.1")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class VulnerabilityAssessment(Base):
    __tablename__ = "vulnerability_assessments"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("vuln"))
    region_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    incident_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    geom: Mapped[object] = mapped_column(
        Geometry(geometry_type="MULTIPOLYGON", srid=4326, spatial_index=True), nullable=False
    )
    susceptibility_level: Mapped[str] = mapped_column(String(32), nullable=False)  # low | moderate | high
    mean_elevation_m: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    mean_slope_deg: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    drainage_proximity_m: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    methodology: Mapped[str] = mapped_column(Text, nullable=False)
    limitations: Mapped[str] = mapped_column(Text, nullable=False)
    source_data: Mapped[str] = mapped_column(String(255), nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    data_role: Mapped[str] = mapped_column(String(32), nullable=False, default="model_estimate")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class SatelliteDownloadStatus(str, Enum):
    """Lifecycle states for Sentinel-1 product downloads."""
    DISCOVERED = "discovered"
    PENDING = "pending"
    DOWNLOADING = "downloading"
    DOWNLOADED = "downloaded"
    PREPROCESSING = "preprocessing"
    PROCESSED = "processed"
    FAILED = "failed"


class SatelliteDownload(Base):
    __tablename__ = "satellite_downloads"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("sdl"))
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    scene_id: Mapped[str] = mapped_column(String(64), ForeignKey("satellite_scenes.id", ondelete="SET NULL"), nullable=True, index=True)
    product_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    product_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    provider: Mapped[str] = mapped_column(String(64), nullable=False, default="cdse")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default=SatelliteDownloadStatus.DISCOVERED.value, index=True)
    local_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    file_size_bytes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    checksum: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    progress_pct: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)
    metadata_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
