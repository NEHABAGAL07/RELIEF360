"""Geographic hierarchy repository backed by PostGIS boundary containment."""

from __future__ import annotations

from typing import Any, List, Optional
import uuid

from sqlalchemy import asc, select
from sqlalchemy.orm import Session

from app.models.geography import AdminRegion
from app.repositories.base import BaseRepository
from app.services.spatial_queries import contains_point, intersects_envelope


class GeographyRepository(BaseRepository[AdminRegion]):
    """Data access layer for normalized hierarchical administrative regions."""

    model = AdminRegion

    def __init__(self, db: Session) -> None:
        super().__init__(db)

    def get_by_lgd_code(self, lgd_code: str) -> Optional[AdminRegion]:
        return self.db.execute(
            select(AdminRegion).where(AdminRegion.lgd_code == lgd_code)
        ).scalars().first()

    def list_regions(
        self,
        region_level: Optional[str] = None,
        parent_id: Optional[uuid.UUID] = None,
        name_query: Optional[str] = None,
        limit: int = 200,
    ) -> List[AdminRegion]:
        stmt = select(AdminRegion)
        if region_level:
            stmt = stmt.where(AdminRegion.region_level == region_level)
        if parent_id is not None:
            stmt = stmt.where(AdminRegion.parent_id == parent_id)
        if name_query:
            stmt = stmt.where(AdminRegion.name.ilike(f"%{name_query.strip()}%"))
        stmt = stmt.order_by(asc(AdminRegion.region_level), asc(AdminRegion.name)).limit(limit)
        return list(self.db.execute(stmt).scalars().all())

    def upsert_region(
        self,
        *,
        name: str,
        region_level: str,
        country_code: str = "IN",
        parent_id: Optional[uuid.UUID] = None,
        lgd_code: Optional[str] = None,
        centroid_geom: Any = None,
        boundary_geom: Any = None,
    ) -> AdminRegion:
        stmt = select(AdminRegion).where(
            AdminRegion.country_code == country_code,
            AdminRegion.region_level == region_level,
            AdminRegion.name == name.strip(),
        )
        if parent_id is not None:
            stmt = stmt.where(AdminRegion.parent_id == parent_id)
        else:
            stmt = stmt.where(AdminRegion.parent_id.is_(None))
        existing = self.db.execute(stmt).scalars().first()

        if not existing and lgd_code:
            existing = self.get_by_lgd_code(lgd_code)

        if existing:
            if lgd_code is not None:
                existing.lgd_code = lgd_code
            if centroid_geom is not None:
                existing.centroid_geom = centroid_geom
            if boundary_geom is not None:
                existing.boundary_geom = boundary_geom
            return existing

        region = AdminRegion(
            parent_id=parent_id,
            country_code=country_code,
            region_level=region_level,
            name=name.strip(),
            lgd_code=lgd_code,
            centroid_geom=centroid_geom,
            boundary_geom=boundary_geom,
        )
        self.db.add(region)
        return region

    def find_regions_containing_point(self, lon: float, lat: float) -> List[AdminRegion]:
        """Return matching administrative hierarchy enclosing a WGS84 point via GiST index."""
        stmt = (
            select(AdminRegion)
            .where(
                AdminRegion.boundary_geom.is_not(None),
                contains_point(AdminRegion.boundary_geom, lon, lat),
            )
            .order_by(asc(AdminRegion.region_level))
        )
        return list(self.db.execute(stmt).scalars().all())

    def find_regions_in_bbox(
        self,
        minx: float,
        miny: float,
        maxx: float,
        maxy: float,
        region_level: Optional[str] = None,
    ) -> List[AdminRegion]:
        stmt = select(AdminRegion).where(
            AdminRegion.boundary_geom.is_not(None),
            intersects_envelope(AdminRegion.boundary_geom, minx, miny, maxx, maxy),
        )
        if region_level:
            stmt = stmt.where(AdminRegion.region_level == region_level)
        return list(self.db.execute(stmt).scalars().all())
