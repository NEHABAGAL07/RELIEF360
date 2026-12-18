import uuid
from datetime import datetime, timezone
from typing import Optional
from geoalchemy2 import Geometry
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

JSONB_TYPE = JSONB().with_variant(JSON(), "sqlite")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_id(prefix: str = "") -> str:
    uid = uuid.uuid4().hex[:12]
    return f"{prefix}_{uid}" if prefix else uid


class DisasterIncident(Base):
    __tablename__ = "disaster_incidents"
    __table_args__ = (
        CheckConstraint("mode IN ('active','historical','demo')", name="ck_incidents_mode"),
        CheckConstraint(
            "data_role IN ('official_reported','satellite_observed','model_estimate','validation_reference','field_confirmed','demo')",
            name="ck_incidents_data_role",
        ),
        CheckConstraint(
            "analysis_status IN ('not_started','processing','completed','failed','unavailable')",
            name="ck_incidents_analysis_status",
        ),
        CheckConstraint(
            "severity IS NULL OR severity IN ('low','moderate','high','critical')",
            name="ck_incidents_severity",
        ),
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0.0 AND confidence <= 1.0)",
            name="ck_incidents_confidence",
        ),
        CheckConstraint("version >= 1", name="ck_incidents_version"),
        CheckConstraint(
            "end_date IS NULL OR start_date IS NULL OR end_date >= start_date",
            name="ck_incidents_date_window",
        ),
        Index(
            "ix_disaster_incidents_active",
            "updated_at",
            postgresql_where=text("status NOT IN ('archived','resolved','closed')"),
        ),
        Index("ix_disaster_incidents_demo_mode_status", "is_demo", "mode", "status"),
        Index("ix_disaster_incidents_state_district", "state", "district"),
        Index("ix_disaster_incidents_hazard_severity", "hazard_type", "severity"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("inc"))
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    hazard_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    mode: Mapped[str] = mapped_column(String(32), nullable=False, default="active", index=True)
    status: Mapped[str] = mapped_column(String(64), nullable=False, default="monitoring", index=True)

    start_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    end_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    date_precision: Mapped[str] = mapped_column(String(32), nullable=False, default="day")
    date_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    admin_region_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("admin_regions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    country: Mapped[str] = mapped_column(String(128), nullable=False, default="India", index=True)
    state: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    district: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    place_names: Mapped[Optional[list]] = mapped_column(JSONB_TYPE, nullable=True)

    centroid_geom: Mapped[Optional[object]] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326, spatial_index=True), nullable=True
    )
    affected_area_geom: Mapped[Optional[object]] = mapped_column(
        Geometry(geometry_type="MULTIPOLYGON", srid=4326, spatial_index=True), nullable=True
    )

    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    severity: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    severity_evidence: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Provenance & data integrity
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    data_role: Mapped[str] = mapped_column(String(32), nullable=False, default="official_reported")
    analysis_status: Mapped[str] = mapped_column(String(32), nullable=False, default="not_started")
    data_availability: Mapped[Optional[dict]] = mapped_column(JSONB_TYPE, nullable=True)
    confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    limitations: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    provenance: Mapped[Optional[dict]] = mapped_column(JSONB_TYPE, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    sources: Mapped[list["IncidentSource"]] = relationship(
        "IncidentSource", back_populates="incident", cascade="all, delete-orphan", passive_deletes=True
    )
    aois: Mapped[list["AreaOfInterest"]] = relationship(
        "AreaOfInterest", back_populates="incident", cascade="all, delete-orphan", passive_deletes=True
    )


class IncidentSource(Base):
    __tablename__ = "incident_sources"
    __table_args__ = (
        UniqueConstraint("incident_id", "source_organization", "external_ref", name="uq_incident_source_ref"),
        CheckConstraint(
            "official_verification_status IN ('official_verified','field_confirmed','unverified','disputed','resolved','demo')",
            name="ck_incident_sources_verification_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("src"))
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_organization: Mapped[str] = mapped_column(String(255), nullable=False)
    external_ref: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    source_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    source_publication_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    retrieval_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    official_verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="unverified")
    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    raw_metadata: Mapped[Optional[dict]] = mapped_column(JSONB_TYPE, nullable=True)

    incident: Mapped["DisasterIncident"] = relationship("DisasterIncident", back_populates="sources")


class AreaOfInterest(Base):
    __tablename__ = "areas_of_interest"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("aoi"))
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    geom: Mapped[object] = mapped_column(
        Geometry(geometry_type="MULTIPOLYGON", srid=4326, spatial_index=True), nullable=False
    )
    source_data: Mapped[str] = mapped_column(String(128), nullable=False, default="operator_drawn")
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    incident: Mapped["DisasterIncident"] = relationship("DisasterIncident", back_populates="aois")


class Place(Base):
    __tablename__ = "places"
    __table_args__ = (
        CheckConstraint("lat >= -90.0 AND lat <= 90.0", name="ck_places_lat_bounds"),
        CheckConstraint("lon >= -180.0 AND lon <= 180.0", name="ck_places_lon_bounds"),
        Index("ix_places_query_provider", "normalized_query", "provider"),
        Index(
            "uq_places_query_provider_ext",
            "normalized_query",
            "provider",
            "external_id",
            unique=True,
            postgresql_where=text("external_id IS NOT NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("plc"))
    normalized_query: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(512), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    feature_type: Mapped[str] = mapped_column(String(64), nullable=False, default="place")
    country: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    state: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    district: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lon: Mapped[float] = mapped_column(Float, nullable=False)
    bbox: Mapped[Optional[list]] = mapped_column(JSONB_TYPE, nullable=True)
    centroid_geom: Mapped[Optional[object]] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326, spatial_index=True), nullable=True
    )
    boundary_geom: Mapped[Optional[object]] = mapped_column(
        Geometry(geometry_type="MULTIPOLYGON", srid=4326, spatial_index=True), nullable=True
    )
    provider: Mapped[str] = mapped_column(String(64), nullable=False, default="nominatim")
    external_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    attribution: Mapped[str] = mapped_column(String(255), nullable=False, default="OpenStreetMap Nominatim")
    cached_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class SavedIncident(Base):
    __tablename__ = "saved_incidents"
    __table_args__ = (
        UniqueConstraint("user_key", "incident_id", name="uq_saved_incident_user"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("sav"))
    user_key: Mapped[str] = mapped_column(String(128), nullable=False, default="default_operator", index=True)
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_incident_created", "incident_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("aud"))
    incident_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("disaster_incidents.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    actor_role: Mapped[str] = mapped_column(String(64), nullable=False, default="operator")
    action: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    details: Mapped[Optional[dict]] = mapped_column(JSONB_TYPE, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)


class AppNotification(Base):
    __tablename__ = "app_notifications"
    __table_args__ = (
        CheckConstraint(
            "severity IN ('info','warning','high','critical')",
            name="ck_app_notifications_severity",
        ),
        Index(
            "ix_app_notifications_unread",
            "incident_id",
            "created_at",
            postgresql_where=text("is_read = false"),
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("ntf"))
    incident_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("disaster_incidents.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    target_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    target_role: Mapped[str] = mapped_column(String(64), nullable=False, default="operator")
    severity: Mapped[str] = mapped_column(String(32), nullable=False, default="info")
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    read_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    metadata_json: Mapped[Optional[dict]] = mapped_column(JSONB_TYPE, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)
