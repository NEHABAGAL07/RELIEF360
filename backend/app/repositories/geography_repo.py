"""Geographic hierarchy repository backed by PostGIS boundary containment."""

from __future__ import annotations

from typing import Any, List, Optional

from sqlalchemy import asc, select
from sqlalchemy.orm import Session

from app.models.geography import AdminRegion
from app.models.incident import new_id
from app.repositories.base import BaseRepository
from app.services.spatial_queries import contains_point, intersects_envelope


class GeographyRepository(BaseRepository[AdminRegion]):
    """Data access layer for normalized hierarchical administrative regions."""

    model = AdminRegion

    def __init__(self, db: Session) -> None:
        super().__init__(db)

    def get_by_iso_or_lgd(self, iso_code: Optional[str] = None, lgd_code: Optional[str] = None) -> Optional[AdminRegion]:
        if lgd_code:
            row = self.db.execute(
                select(AdminRegion).where(AdminRegion.lgd_code == lgd_code)
            ).scalars().first()
            if row:
                return row
        if iso_code:
            return self.db.execute(
                select(AdminRegion).where(AdminRegion.iso_code == iso_code)
            ).scalars().first()
        return None

    def list_regions(
        self,
        admin_level: Optional[str] = None,
        parent_id: Optional[str] = None,
        name_query: Optional[str] = None,
        limit: int = 200,
    ) -> List[AdminRegion]:
        stmt = select(AdminRegion)
        if admin_level:
            stmt = stmt.where(AdminRegion.admin_level == admin_level)
        if parent_id:
            stmt = stmt.where(AdminRegion.parent_id == parent_id)
        if name_query:
            stmt = stmt.where(AdminRegion.name.ilike(f"%{name_query.strip()}%"))
        stmt = stmt.order_by(asc(AdminRegion.admin_level), asc(AdminRegion.name)).limit(limit)
        return list(self.db.execute(stmt).scalars().all())

    def upsert_region(
        self,
        name: str,
        admin_level: str,
        parent_id: Optional[str] = None,
        iso_code: Optional[str] = None,
        lgd_code: Optional[str] = None,
        population: Optional[int] = None,
        centroid_geom: Any = None,
        boundary_geom: Any = None,
        source_data: str = "LGD / OSM",
    ) -> AdminRegion:
        existing = self.get_by_iso_or_lgd(iso_code=iso_code, lgd_code=lgd_code)
        if not existing:
            stmt = select(AdminRegion).where(
                AdminRegion.name == name.strip(),
                AdminRegion.admin_level == admin_level,
            )
            if parent_id is not None:
                stmt = stmt.where(AdminRegion.parent_id == parent_id)
            else:
                stmt = stmt.where(AdminRegion.parent_id.is_(None))
            existing = self.db.execute(stmt).scalars().first()

        if existing:
            existing.population = population if population is not None else existing.population
            if centroid_geom is not None:
                existing.centroid_geom = centroid_geom
            if boundary_geom is not None:
                existing.boundary_geom = boundary_geom
            existing.source_data = source_data
            return existing

        region = AdminRegion(
            id=new_id("reg"),
            parent_id=parent_id,
            admin_level=admin_level,
            name=name.strip(),
            iso_code=iso_code,
            lgd_code=lgd_code,
            population=population,
            centroid_geom=centroid_geom,
            boundary_geom=boundary_geom,
            source_data=source_data,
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
            .order_by(asc(AdminRegion.admin_level))
        )
        return list(self.db.execute(stmt).scalars().all())

    def find_regions_in_bbox(
        self,
        minx: float,
        miny: float,
        maxx: float,
        maxy: float,
        admin_level: Optional[str] = None,
    ) -> List[AdminRegion]:
        stmt = select(AdminRegion).where(
            AdminRegion.boundary_geom.is_not(None),
            intersects_envelope(AdminRegion.boundary_geom, minx, miny, maxx, maxy),
        )
        if admin_level:
            stmt = stmt.where(AdminRegion.admin_level == admin_level)
        return list(self.db.execute(stmt).scalars().all())
