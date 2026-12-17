"""Optimized PostgreSQL/PostGIS read-model repository for the Command Center dashboard."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from typing import Any, Dict, List, Optional, Sequence

from geoalchemy2 import functions as geo_func
from sqlalchemy import case, desc, func, select
from sqlalchemy.orm import Session

from app.models.geospatial import (
    FloodPolygon,
    InfrastructureAsset,
    PopulationExposure,
    RoadSegment,
    SatelliteScene,
    VulnerabilityAssessment,
)
from app.models.incident import AppNotification, DisasterIncident, Place
from app.models.operations import FieldReport, OfficialAlert, RescueTeam
from app.models.telemetry import HydroWeatherObservation, MonitoringStation
from app.repositories.base import BaseRepository
from app.services.spatial_queries import geojson_expr

_ACTIVE_EXCLUSIONS = ("archived", "resolved", "closed")


class DashboardRepository(BaseRepository[DisasterIncident]):
    """
    Set-based SQL & PostGIS read projections for real-time Command Center endpoints.

    Replaces full-table ORM hydration with SQL ``COUNT(CASE ...)``,
    ``DISTINCT ON (incident_id)``, ``GROUP BY incident_id``, and in-database
    ``ST_AsGeoJSON(ST_SimplifyPreserveTopology(...))`` geometry serialization.
    """

    model = DisasterIncident

    def __init__(self, db: Session) -> None:
        super().__init__(db)

    def get_latest_population_per_incident(
        self, incident_ids: Sequence[str]
    ) -> List[PopulationExposure]:
        """Fetch only the newest PopulationExposure row per active incident via DISTINCT ON."""
        if not incident_ids:
            return []
        stmt = (
            select(PopulationExposure)
            .where(PopulationExposure.incident_id.in_(list(incident_ids)))
            .distinct(PopulationExposure.incident_id)
            .order_by(
                PopulationExposure.incident_id,
                desc(PopulationExposure.processing_timestamp),
            )
        )
        return list(self.db.execute(stmt).scalars().all())

    def get_incident_blocker_counts(
        self, incident_ids: Sequence[str]
    ) -> Dict[str, Dict[str, int]]:
        """
        Return ``{incident_id: {"blocked_roads": ..., "blocked_bridges": ..., "field_reports": ...}}``
        using 3 lightweight ``GROUP BY`` SQL count queries instead of scanning all geometries/rows.
        """
        counts: Dict[str, Dict[str, int]] = {}
        if not incident_ids:
            return counts
        ids = list(incident_ids)

        for inc_id, cnt in self.db.execute(
            select(RoadSegment.incident_id, func.count(RoadSegment.id))
            .where(
                RoadSegment.incident_id.in_(ids),
                RoadSegment.operational_status.in_(["blocked", "destroyed"]),
            )
            .group_by(RoadSegment.incident_id)
        ).all():
            counts.setdefault(inc_id, {"blocked_roads": 0, "blocked_bridges": 0, "field_reports": 0})
            counts[inc_id]["blocked_roads"] = int(cnt or 0)

        for inc_id, cnt in self.db.execute(
            select(InfrastructureAsset.incident_id, func.count(InfrastructureAsset.id))
            .where(
                InfrastructureAsset.incident_id.in_(ids),
                InfrastructureAsset.asset_type == "bridge",
                InfrastructureAsset.operational_status.in_(["blocked", "destroyed"]),
            )
            .group_by(InfrastructureAsset.incident_id)
        ).all():
            counts.setdefault(inc_id, {"blocked_roads": 0, "blocked_bridges": 0, "field_reports": 0})
            counts[inc_id]["blocked_bridges"] = int(cnt or 0)

        for inc_id, cnt in self.db.execute(
            select(FieldReport.incident_id, func.count(FieldReport.id))
            .where(FieldReport.incident_id.in_(ids))
            .group_by(FieldReport.incident_id)
        ).all():
            counts.setdefault(inc_id, {"blocked_roads": 0, "blocked_bridges": 0, "field_reports": 0})
            counts[inc_id]["field_reports"] = int(cnt or 0)

        return counts

    def get_facility_overview_counts(
        self,
        *,
        active_ids: Sequence[str],
        incident_id: Optional[str],
        include_demo: bool,
    ) -> Dict[str, Dict[str, Any]]:
        """SQL conditional counts for hospitals and shelters in overview KPIs."""
        stmt = select(
            InfrastructureAsset.asset_type,
            func.count(InfrastructureAsset.id).label("total"),
            func.count(
                case((InfrastructureAsset.operational_status.notin_(["blocked", "destroyed"]), 1))
            ).label("operational"),
            func.count(case((InfrastructureAsset.operational_status == "open", 1))).label("confirmed_open"),
            func.bool_or(InfrastructureAsset.is_demo).label("has_demo"),
            func.max(InfrastructureAsset.created_at).label("last_updated"),
        ).where(InfrastructureAsset.asset_type.in_(["hospital", "shelter"]))

        if active_ids:
            stmt = stmt.where(InfrastructureAsset.incident_id.in_(list(active_ids)))
        elif incident_id:
            stmt = stmt.where(InfrastructureAsset.incident_id == incident_id)
        if not include_demo:
            stmt = stmt.where(InfrastructureAsset.is_demo.is_(False))
        stmt = stmt.group_by(InfrastructureAsset.asset_type)

        out: Dict[str, Dict[str, Any]] = {
            "hospital": {"total": 0, "operational": 0, "confirmed_open": 0, "has_demo": False, "last_updated": None},
            "shelter": {"total": 0, "operational": 0, "confirmed_open": 0, "has_demo": False, "last_updated": None},
        }
        if not (active_ids or not incident_id):
            return out

        for atype, total, operational, confirmed_open, has_demo, last_upd in self.db.execute(stmt).all():
            if atype in out:
                out[atype] = {
                    "total": int(total or 0),
                    "operational": int(operational or 0),
                    "confirmed_open": int(confirmed_open or 0),
                    "has_demo": bool(has_demo),
                    "last_updated": last_upd,
                }
        return out

    def get_team_overview_counts(
        self,
        *,
        active_ids: Sequence[str],
        incident_id: Optional[str],
        include_demo: bool,
        now: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """SQL conditional counts + 24h trend buckets for RescueTeams."""
        ref_now = now or datetime.now(timezone.utc)
        cutoff_24h = ref_now - timedelta(hours=24)
        cutoff_48h = ref_now - timedelta(hours=48)
        stmt = select(
            func.count(RescueTeam.id).label("total"),
            func.count(case((RescueTeam.status.in_(["available", "deployed", "active"]), 1))).label("active"),
            func.count(case((RescueTeam.status == "deployed", 1))).label("deployed"),
            func.count(case((RescueTeam.status == "available", 1))).label("available"),
            func.count(case((RescueTeam.updated_at >= cutoff_24h, 1))).label("recent_24h"),
            func.count(
                case(((RescueTeam.updated_at >= cutoff_48h) & (RescueTeam.updated_at < cutoff_24h), 1))
            ).label("prev_24h"),
            func.bool_or(RescueTeam.is_demo).label("has_demo"),
            func.max(RescueTeam.updated_at).label("last_updated"),
        )
        if active_ids:
            stmt = stmt.where(RescueTeam.incident_id.in_(list(active_ids)))
        elif incident_id:
            stmt = stmt.where(RescueTeam.incident_id == incident_id)
        if not include_demo:
            stmt = stmt.where(RescueTeam.is_demo.is_(False))

        empty = {
            "total": 0,
            "active": 0,
            "deployed": 0,
            "available": 0,
            "recent_24h": 0,
            "prev_24h": 0,
            "has_demo": False,
            "last_updated": None,
        }
        if not (active_ids or not incident_id):
            return empty

        row = self.db.execute(stmt).first()
        if not row:
            return empty
        return {
            "total": int(row[0] or 0),
            "active": int(row[1] or 0),
            "deployed": int(row[2] or 0),
            "available": int(row[3] or 0),
            "recent_24h": int(row[4] or 0),
            "prev_24h": int(row[5] or 0),
            "has_demo": bool(row[6]),
            "last_updated": row[7],
        }

    def get_map_flood_features_simplified(
        self,
        incident_ids: Sequence[str],
        simplify_tolerance: float = 0.0015,
    ) -> List[Dict[str, Any]]:
        """Serialize FloodPolygon map layers inside PostGIS using ST_AsGeoJSON + ST_SimplifyPreserveTopology."""
        if not incident_ids:
            return []
        stmt = select(
            FloodPolygon.id,
            FloodPolygon.incident_id,
            FloodPolygon.severity_class,
            FloodPolygon.area_km2,
            FloodPolygon.source_data,
            FloodPolygon.is_demo,
            FloodPolygon.data_role,
            geojson_expr(FloodPolygon.geom, simplify_tolerance=simplify_tolerance).label("geojson"),
        ).where(
            FloodPolygon.incident_id.in_(list(incident_ids)),
            FloodPolygon.data_role != "validation_reference",
            FloodPolygon.geom.is_not(None),
        )
        features: List[Dict[str, Any]] = []
        for pid, inc_id, sev, area_km2, src, is_demo, data_role, gj_str in self.db.execute(stmt).all():
            if not gj_str:
                continue
            features.append({
                "type": "Feature",
                "id": pid,
                "geometry": json.loads(gj_str),
                "properties": {
                    "id": pid,
                    "incident_id": inc_id,
                    "feature_type": "flood_polygon",
                    "name": f"Flood Extent ({sev or 'mapped'})",
                    "severity_class": sev,
                    "area_km2": area_km2,
                    "source_data": src,
                    "is_demo": is_demo,
                    "data_role": data_role,
                },
            })
        return features

    def get_telemetry_alert_summary(self, include_demo: bool = True) -> Dict[str, int]:
        """Count monitoring stations currently reporting warning/danger/extreme observations."""
        obs_stmt = (
            select(HydroWeatherObservation.station_id, HydroWeatherObservation.alert_state)
            .distinct(HydroWeatherObservation.station_id)
            .order_by(
                HydroWeatherObservation.station_id,
                desc(HydroWeatherObservation.observed_at),
            )
        )
        if not include_demo:
            obs_stmt = obs_stmt.where(HydroWeatherObservation.is_demo.is_(False))
        sub = obs_stmt.subquery()
        row = self.db.execute(
            select(
                func.count(sub.c.station_id).label("stations_reporting"),
                func.count(case((sub.c.alert_state.in_(["warning", "danger", "extreme"]), 1))).label(
                    "elevated_stations"
                ),
            )
        ).first()
        if not row:
            return {"stations_reporting": 0, "elevated_stations": 0}
        return {
            "stations_reporting": int(row[0] or 0),
            "elevated_stations": int(row[1] or 0),
        }
