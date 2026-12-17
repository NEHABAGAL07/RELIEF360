"""Incident registry, AOI, notifications, and audit log repository."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models.incident import (
    AppNotification,
    AreaOfInterest,
    AuditLog,
    DisasterIncident,
    Place,
    SavedIncident,
    new_id,
)
from app.repositories.base import BaseRepository
from app.services.spatial_queries import (
    geography_distance_m,
    intersects_envelope,
    knn_distance_order,
    point_4326,
    within_distance_m,
)


class IncidentRepository(BaseRepository[DisasterIncident]):
    """Data access layer for DisasterIncident, AOIs, Places, Notifications, and AuditLogs."""

    model = DisasterIncident

    def __init__(self, db: Session) -> None:
        super().__init__(db)

    def get_with_sources(self, incident_id: str) -> Optional[DisasterIncident]:
        stmt = (
            select(DisasterIncident)
            .options(joinedload(DisasterIncident.sources))
            .where(DisasterIncident.id == incident_id)
        )
        return self.db.execute(stmt).unique().scalar_one_or_none()

    def list_filtered(
        self,
        *,
        q: Optional[str] = None,
        hazard: Optional[str] = None,
        mode: Optional[str] = None,
        status: Optional[str] = None,
        state: Optional[str] = None,
        district: Optional[str] = None,
        severity: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        bbox_bounds: Optional[Tuple[float, float, float, float]] = None,
        include_demo: bool = True,
        sort: str = "updated_desc",
        page: int = 1,
        page_size: int = 20,
    ) -> Tuple[List[DisasterIncident], int]:
        stmt = select(DisasterIncident).options(joinedload(DisasterIncident.sources))
        if not include_demo:
            stmt = stmt.where(DisasterIncident.is_demo.is_(False))

        if q:
            like = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    DisasterIncident.name.ilike(like),
                    DisasterIncident.description.ilike(like),
                    DisasterIncident.state.ilike(like),
                    DisasterIncident.district.ilike(like),
                )
            )
        if hazard:
            stmt = stmt.where(DisasterIncident.hazard_type == hazard)
        if mode:
            stmt = stmt.where(DisasterIncident.mode == mode)
        if status:
            stmt = stmt.where(DisasterIncident.status == status)
        if state:
            stmt = stmt.where(DisasterIncident.state.ilike(f"%{state.strip()}%"))
        if district:
            stmt = stmt.where(DisasterIncident.district.ilike(f"%{district.strip()}%"))
        if severity:
            stmt = stmt.where(DisasterIncident.severity == severity)
        if start_date:
            stmt = stmt.where(DisasterIncident.start_date >= start_date)
        if end_date:
            stmt = stmt.where(DisasterIncident.start_date <= end_date)
        if bbox_bounds is not None:
            minx, miny, maxx, maxy = bbox_bounds
            stmt = stmt.where(
                or_(
                    intersects_envelope(DisasterIncident.centroid_geom, minx, miny, maxx, maxy),
                    intersects_envelope(DisasterIncident.affected_area_geom, minx, miny, maxx, maxy),
                )
            )

        total = int(self.db.execute(select(func.count()).select_from(stmt.subquery())).scalar() or 0)
        order_map = {
            "updated_desc": desc(DisasterIncident.updated_at),
            "start_desc": desc(DisasterIncident.start_date),
            "start_asc": asc(DisasterIncident.start_date),
            "name_asc": asc(DisasterIncident.name),
        }
        stmt = (
            stmt.order_by(order_map.get(sort, desc(DisasterIncident.updated_at)))
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        rows = list(self.db.execute(stmt).unique().scalars().all())
        return rows, total

    def find_within_radius(
        self,
        lon: float,
        lat: float,
        radius_m: float = 100_000.0,
        include_demo: bool = True,
        limit: int = 20,
    ) -> List[Dict[str, Any]]:
        """Find nearby incidents using PostGIS ST_DWithin and GiST KNN ordering."""
        target = point_4326(lon, lat)
        dist_col = geography_distance_m(DisasterIncident.centroid_geom, target).label("distance_m")
        stmt = (
            select(DisasterIncident, dist_col)
            .where(
                DisasterIncident.centroid_geom.is_not(None),
                within_distance_m(DisasterIncident.centroid_geom, target, radius_m),
            )
            .order_by(knn_distance_order(DisasterIncident.centroid_geom, lon, lat))
            .limit(limit)
        )
        if not include_demo:
            stmt = stmt.where(DisasterIncident.is_demo.is_(False))
        return [
            {"incident": inc, "distance_km": round(float(d_m) / 1000.0, 2) if d_m is not None else None}
            for inc, d_m in self.db.execute(stmt).all()
        ]

    def list_non_demo_match_candidates(self) -> List[Tuple[str, Optional[str], Optional[str]]]:
        """Lightweight projection for batch region-text matching (eliminates N+1 queries)."""
        stmt = (
            select(DisasterIncident.id, DisasterIncident.state, DisasterIncident.district)
            .where(DisasterIncident.is_demo.is_(False))
            .order_by(desc(DisasterIncident.updated_at))
        )
        return list(self.db.execute(stmt).all())

    def record_audit(
        self,
        action: str,
        entity_type: str,
        entity_id: Optional[str] = None,
        incident_id: Optional[str] = None,
        actor_role: str = "operator",
        user_id: Optional[str] = None,
        details: Optional[dict] = None,
    ) -> AuditLog:
        entry = AuditLog(
            id=new_id("aud"),
            incident_id=incident_id,
            user_id=user_id,
            actor_role=actor_role,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            details=details or {},
        )
        self.db.add(entry)
        return entry

    def add_notification(
        self,
        title: str,
        message: str,
        incident_id: Optional[str] = None,
        target_role: str = "operator",
        target_user_id: Optional[str] = None,
        severity: str = "info",
        metadata_json: Optional[dict] = None,
    ) -> AppNotification:
        ntf = AppNotification(
            id=new_id("ntf"),
            incident_id=incident_id,
            target_role=target_role,
            target_user_id=target_user_id,
            severity=severity,
            title=title,
            message=message,
            metadata_json=metadata_json or {},
        )
        self.db.add(ntf)
        return ntf

    def list_aois(self, incident_id: Optional[str] = None, limit: int = 100) -> List[AreaOfInterest]:
        stmt = select(AreaOfInterest).order_by(desc(AreaOfInterest.created_at))
        if incident_id:
            stmt = stmt.where(AreaOfInterest.incident_id == incident_id)
        return list(self.db.execute(stmt.limit(limit)).scalars().all())

    def list_saved_incidents(self, user_id: Optional[str] = None) -> List[SavedIncident]:
        stmt = select(SavedIncident).order_by(desc(SavedIncident.created_at))
        if user_id:
            stmt = stmt.where(SavedIncident.user_id == user_id)
        return list(self.db.execute(stmt).scalars().all())

    def list_places_by_query(self, normalized_query: str, limit: int = 10) -> List[Place]:
        stmt = (
            select(Place)
            .where(Place.normalized_query == normalized_query)
            .order_by(desc(Place.created_at))
            .limit(limit)
        )
        return list(self.db.execute(stmt).scalars().all())
