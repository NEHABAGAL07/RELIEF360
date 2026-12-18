import uuid
from datetime import datetime, timezone
from typing import Optional
from geoalchemy2 import Geometry
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AdminRegion(Base):
    """Normalized administrative boundary hierarchy (Country -> State -> District -> Subdistrict)."""

    __tablename__ = "admin_regions"
    __table_args__ = (
        CheckConstraint(
            "region_level IN ('country','state','district','subdistrict','region')",
            name="ck_admin_regions_level",
        ),
        UniqueConstraint(
            "country_code",
            "region_level",
            "name",
            "parent_id",
            name="uq_admin_regions_hierarchy",
        ),
        Index("ix_admin_regions_level_name", "region_level", "name"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    parent_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("admin_regions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    country_code: Mapped[str] = mapped_column(String(8), nullable=False, default="IN")
    region_level: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    lgd_code: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    centroid_geom: Mapped[Optional[object]] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326, spatial_index=True), nullable=True
    )
    boundary_geom: Mapped[Optional[object]] = mapped_column(
        Geometry(geometry_type="MULTIPOLYGON", srid=4326, spatial_index=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    parent: Mapped[Optional["AdminRegion"]] = relationship(
        "AdminRegion", remote_side=[id], back_populates="children"
    )
    children: Mapped[list["AdminRegion"]] = relationship(
        "AdminRegion", back_populates="parent"
    )
