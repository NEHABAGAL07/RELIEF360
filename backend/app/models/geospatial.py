import uuid
from datetime import datetime
from enum import Enum
from typing import Optional
from geoalchemy2 import Geometry
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.incident import JSONB_TYPE, new_id, utcnow


class SatelliteScene(Base):
    __tablename__ = "satellite_scenes"
    __table_args__ = (
        UniqueConstraint("incident_id", "provider", "scene_id", name="uq_satellite_scene_inc_prov"),
        CheckConstraint("role IN ('pre_event','post_event')", name="ck_satellite_scenes_role"),
        CheckConstraint(
            "cloud_cover_pct IS NULL OR (cloud_cover_pct >= 0.0 AND cloud_cover_pct <= 100.0)",
            name="ck_satellite_scenes_cloud_pct",
        ),
        CheckConstraint(
            "product_size_mb IS NULL OR product_size_mb >= 0.0",
            name="ck_satellite_scenes_size_mb",
        ),
        Index("ix_satellite_scenes_inc_acq", "incident_id", "acquisition_time"),
        Index("ix_satellite_scenes_meta_gin", "metadata_json", postgresql_using="gin"),
    )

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
    metadata_json: Mapped[Optional[dict]] = mapped_column(JSONB_TYPE, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    data_role: Mapped[str] = mapped_column(String(32), nullable=False, default="satellite_observed")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class ProcessingJob(Base):
    __tablename__ = "processing_jobs"
    __table_args__ = (
        CheckConstraint("progress_pct >= 0 AND progress_pct <= 100", name="ck_processing_jobs_progress"),
        Index("ix_processing_jobs_inc_type_created", "incident_id", "job_type", "created_at"),
        Index(
            "ix_processing_jobs_active",
            "status",
            postgresql_where=text("status IN ('queued','running','processing')"),
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("job"))
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    job_type: Mapped[str] = mapped_column(String(64), nullable=False)  # flood_analysis | osm_ingest | connectivity | validation | sar_preprocessing
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued", index=True)
    progress_pct: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    stage: Mapped[str] = mapped_column(String(128), nullable=False, default="queued")
    parameters: Mapped[Optional[dict]] = mapped_column(JSONB_TYPE, nullable=True)
    result_summary: Mapped[Optional[dict]] = mapped_column(JSONB_TYPE, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    pipeline_version: Mapped[str] = mapped_column(String(64), nullable=False, default="0.1.0")
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class FloodResult(Base):
    __tablename__ = "flood_results"
    __table_args__ = (
        CheckConstraint(
            "total_area_km2 IS NULL OR total_area_km2 >= 0.0",
            name="ck_flood_results_area_nonneg",
        ),
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0.0 AND confidence <= 1.0)",
            name="ck_flood_results_confidence",
        ),
        CheckConstraint(
            "data_role <> 'validation_reference'",
            name="ck_flood_results_no_validation_ref",
        ),
        Index("ix_flood_results_inc_ts", "incident_id", "processing_timestamp"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("fld"))
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    job_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("processing_jobs.id", ondelete="SET NULL"), nullable=True, index=True
    )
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
    provenance: Mapped[Optional[dict]] = mapped_column(JSONB_TYPE, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    data_role: Mapped[str] = mapped_column(String(32), nullable=False, default="model_estimate")


class FloodPolygon(Base):
    __tablename__ = "flood_polygons"
    __table_args__ = (
        CheckConstraint("area_km2 >= 0.0", name="ck_flood_polygons_area_nonneg"),
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0.0 AND confidence <= 1.0)",
            name="ck_flood_polygons_confidence",
        ),
        CheckConstraint(
            "data_role <> 'validation_reference'",
            name="ck_flood_polygons_no_validation_ref",
        ),
        Index(
            "ix_flood_polygons_non_validation",
            "incident_id",
            postgresql_where=text("data_role <> 'validation_reference'"),
        ),
    )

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
    __table_args__ = (
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0.0 AND confidence <= 1.0)",
            name="ck_infra_confidence",
        ),
        Index("ix_infra_inc_type_exp", "incident_id", "asset_type", "exposure_status"),
        Index("ix_infra_inc_type_op", "incident_id", "asset_type", "operational_status"),
        Index(
            "uq_infra_incident_osm_type",
            "incident_id",
            "osm_id",
            "asset_type",
            unique=True,
            postgresql_where=text("osm_id IS NOT NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("inf"))
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    asset_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)  # building | hospital | shelter | bridge | school | government | critical_infra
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
    attributes: Mapped[Optional[dict]] = mapped_column(JSONB_TYPE, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class ShelterStatus(Base):
    """Structured 1:1 relief shelter capacity, occupancy, and utility status."""

    __tablename__ = "shelter_statuses"
    __table_args__ = (
        CheckConstraint(
            "total_capacity IS NULL OR total_capacity >= 0",
            name="ck_shelter_statuses_capacity_nonneg",
        ),
        CheckConstraint(
            "current_occupancy IS NULL OR current_occupancy >= 0",
            name="ck_shelter_statuses_occupancy_nonneg",
        ),
        CheckConstraint(
            "total_capacity IS NULL OR current_occupancy IS NULL OR current_occupancy <= total_capacity",
            name="ck_shelter_statuses_occupancy_le_capacity",
        ),
        CheckConstraint(
            "water_supply_status IN ('available','limited','unavailable','unknown')",
            name="ck_shelter_statuses_water_supply",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    asset_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("infrastructure_assets.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    incident_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("disaster_incidents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    total_capacity: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    current_occupancy: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    medical_aid_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    water_supply_status: Mapped[str] = mapped_column(String(32), nullable=False, default="unknown")
    power_backup: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_by: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class Settlement(Base):
    __tablename__ = "settlements"
    __table_args__ = (
        CheckConstraint(
            "population_estimate IS NULL OR population_estimate >= 0",
            name="ck_settlements_pop_nonneg",
        ),
        Index("ix_settlements_inc_iso_exp", "incident_id", "isolation_status", "exposure_status"),
        Index(
            "uq_settlement_incident_osm",
            "incident_id",
            "osm_id",
            unique=True,
            postgresql_where=text("osm_id IS NOT NULL"),
        ),
    )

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
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class PopulationExposure(Base):
    __tablename__ = "population_exposures"
    __table_args__ = (
        CheckConstraint("total_exposed IS NULL OR total_exposed >= 0", name="ck_pop_exp_total_nonneg"),
        CheckConstraint("uncertainty_low IS NULL OR uncertainty_low >= 0", name="ck_pop_exp_low_nonneg"),
        CheckConstraint("uncertainty_high IS NULL OR uncertainty_high >= 0", name="ck_pop_exp_high_nonneg"),
        Index("ix_population_exposures_inc_ts", "incident_id", "processing_timestamp"),
    )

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
    __table_args__ = (
        CheckConstraint("length_m IS NULL OR length_m >= 0.0", name="ck_road_segments_length_nonneg"),
        CheckConstraint("max_speed_kmh IS NULL OR max_speed_kmh > 0.0", name="ck_road_segments_speed_pos"),
        Index("ix_road_segments_inc_op_flood", "incident_id", "operational_status", "flood_exposed"),
        Index(
            "uq_road_incident_osm",
            "incident_id",
            "osm_id",
            unique=True,
            postgresql_where=text("osm_id IS NOT NULL"),
        ),
    )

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
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class ValidationRun(Base):
    """
    Strictly isolated validation table for comparing model flood results against
    published reference delineation/damage products (e.g., Copernicus EMS EMSR927).
    Reference products here MUST NEVER be read by model training or inference pipelines.
    """

    __tablename__ = "validation_runs"
    __table_args__ = (
        CheckConstraint("data_role = 'validation_reference'", name="ck_validation_runs_data_role"),
        CheckConstraint("iou IS NULL OR (iou >= 0.0 AND iou <= 1.0)", name="ck_validation_runs_iou"),
        CheckConstraint("f1_score IS NULL OR (f1_score >= 0.0 AND f1_score <= 1.0)", name="ck_validation_runs_f1"),
        CheckConstraint("precision IS NULL OR (precision >= 0.0 AND precision <= 1.0)", name="ck_validation_runs_precision"),
        CheckConstraint("recall IS NULL OR (recall >= 0.0 AND recall <= 1.0)", name="ck_validation_runs_recall"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("val"))
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    flood_result_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("flood_results.id", ondelete="SET NULL"), nullable=True, index=True
    )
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
    __table_args__ = (
        CheckConstraint(
            "susceptibility_level IN ('low','moderate','high')",
            name="ck_vulnerability_level",
        ),
        Index("ix_vulnerability_inc_level", "incident_id", "susceptibility_level"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("vuln"))
    region_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    incident_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("disaster_incidents.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    admin_region_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("admin_regions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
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
    __table_args__ = (
        CheckConstraint(
            "file_size_bytes IS NULL OR file_size_bytes >= 0",
            name="ck_satellite_downloads_size_nonneg",
        ),
        CheckConstraint(
            "progress_pct >= 0 AND progress_pct <= 100",
            name="ck_satellite_downloads_progress",
        ),
        CheckConstraint(
            "status IN ('discovered','pending','downloading','downloaded','preprocessing','processed','failed')",
            name="ck_satellite_downloads_status",
        ),
        Index("ix_satellite_downloads_inc_status", "incident_id", "status"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("sdl"))
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    scene_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("satellite_scenes.id", ondelete="SET NULL"), nullable=True, index=True
    )
    product_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    product_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    provider: Mapped[str] = mapped_column(String(64), nullable=False, default="cdse")
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=SatelliteDownloadStatus.DISCOVERED.value, index=True
    )
    local_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    file_size_bytes: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    checksum: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    progress_pct: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)
    metadata_json: Mapped[Optional[dict]] = mapped_column(JSONB_TYPE, nullable=True)
