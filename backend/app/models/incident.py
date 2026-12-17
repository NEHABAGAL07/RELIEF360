import uuid
from datetime import datetime, timezone
from typing import Optional
from geoalchemy2 import Geometry
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_id(prefix: str = "") -> str:
    uid = uuid.uuid4().hex[:12]
    return f"{prefix}_{uid}" if prefix else uid


class DisasterIncident(Base):
    __tablename__ = "disaster_incidents"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("inc"))
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    hazard_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    mode: Mapped[str] = mapped_column(String(32), nullable=False, default="active", index=True)
    status: Mapped[str] = mapped_column(String(64), nullable=False, default="monitoring", index=True)

    start_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    end_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    date_precision: Mapped[str] = mapped_column(String(32), nullable=False, default="day")
    date_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    country: Mapped[str] = mapped_column(String(128), nullable=False, default="India", index=True)
    state: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    district: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    place_names: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)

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
    data_availability: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    limitations: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    provenance: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    sources: Mapped[list["IncidentSource"]] = relationship(
        "IncidentSource", back_populates="incident", cascade="all, delete-orphan"
    )
    aois: Mapped[list["AreaOfInterest"]] = relationship(
        "AreaOfInterest", back_populates="incident", cascade="all, delete-orphan"
    )


class IncidentSource(Base):
    __tablename__ = "incident_sources"
    __table_args__ = (
        UniqueConstraint("incident_id", "source_organization", "external_ref", name="uq_incident_source_ref"),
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
    raw_metadata: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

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
        Index("ix_places_query_provider", "normalized_query", "provider"),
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
    bbox: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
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
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("aud"))
    incident_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    actor_role: Mapped[str] = mapped_column(String(64), nullable=False, default="operator")
    action: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    details: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)


class AppNotification(Base):
    __tablename__ = "app_notifications"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("ntf"))
    incident_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    target_role: Mapped[str] = mapped_column(String(64), nullable=False, default="operator")
    severity: Mapped[str] = mapped_column(String(32), nullable=False, default="info")
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    metadata_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)
