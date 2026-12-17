"""PostGIS geospatial repository for flood analysis, infrastructure, roads, and shelters."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

from geoalchemy2 import functions as geo_func
from sqlalchemy import case, func, select, update
from sqlalchemy.orm import Session

from app.models.geospatial import (
    FloodPolygon,
    FloodResult,
    InfrastructureAsset,
    PopulationExposure,
    ProcessingJob,
    RoadSegment,
    SatelliteDownload,
    SatelliteScene,
    Settlement,
    VulnerabilityAssessment,
)
from app.models.operations import ShelterStatus
from app.repositories.base import BaseRepository, is_postgresql_session
from app.services.spatial_queries import (
    geography_distance_m,
    intersects_flood_exists,
    knn_distance_order,
    point_4326,
    within_distance_m,
)


class GeospatialRepository(BaseRepository[InfrastructureAsset]):
    """PostGIS-backed queries, aggregations, exposure updates, and bulk ingestion."""

    model = InfrastructureAsset

    def __init__(self, db: Session) -> None:
        super().__init__(db)

    # --- Summary Aggregations (replaces Python full-table scans) ---
    def get_asset_summary_counts(self, incident_id: str) -> Dict[str, int]:
        """Single SQL conditional aggregation over infrastructure_assets for an incident."""
        blocked_states = ("blocked", "destroyed")
        stmt = select(
            func.count(case((InfrastructureAsset.asset_type == "building", 1))).label("buildings_total"),
            func.count(
                case(
                    (
                        (InfrastructureAsset.asset_type == "building")
                        & (InfrastructureAsset.exposure_status == "potentially_exposed"),
                        1,
                    )
                )
            ).label("buildings_exposed"),
            func.count(case((InfrastructureAsset.asset_type == "hospital", 1))).label("hospitals_total"),
            func.count(case((InfrastructureAsset.asset_type == "shelter", 1))).label("shelters_total"),
            func.count(case((InfrastructureAsset.asset_type == "bridge", 1))).label("bridges_total"),
            func.count(
                case(
                    (
                        (InfrastructureAsset.asset_type == "bridge")
                        & (InfrastructureAsset.operational_status.in_(blocked_states)),
                        1,
                    )
                )
            ).label("bridges_blocked"),
        ).where(InfrastructureAsset.incident_id == incident_id)
        row = self.db.execute(stmt).first()
        if not row:
            return {
                "buildings_total": 0,
                "buildings_exposed": 0,
                "hospitals_total": 0,
                "shelters_total": 0,
                "bridges_total": 0,
                "bridges_blocked": 0,
            }
        return {
            "buildings_total": int(row[0] or 0),
            "buildings_exposed": int(row[1] or 0),
            "hospitals_total": int(row[2] or 0),
            "shelters_total": int(row[3] or 0),
            "bridges_total": int(row[4] or 0),
            "bridges_blocked": int(row[5] or 0),
        }

    def get_road_summary_counts(self, incident_id: str) -> Dict[str, Any]:
        """Single SQL conditional aggregation over road_segments for an incident."""
        blocked_states = ("blocked", "destroyed")
        stmt = select(
            func.count(RoadSegment.id).label("roads_total"),
            func.count(case((RoadSegment.flood_exposed.is_(True), 1))).label("roads_exposed"),
            func.count(case((RoadSegment.operational_status.in_(blocked_states), 1))).label("roads_blocked"),
            func.coalesce(
                func.sum(case((RoadSegment.flood_exposed.is_(True), RoadSegment.length_m), else_=0.0)),
                0.0,
            ).label("exposed_length_m"),
        ).where(RoadSegment.incident_id == incident_id)
        row = self.db.execute(stmt).first()
        if not row:
            return {"roads_total": 0, "roads_exposed": 0, "roads_blocked": 0, "exposed_road_km": 0.0}
        return {
            "roads_total": int(row[0] or 0),
            "roads_exposed": int(row[1] or 0),
            "roads_blocked": int(row[2] or 0),
            "exposed_road_km": round(float(row[3] or 0.0) / 1000.0, 2),
        }

    def get_settlement_summary_counts(self, incident_id: str) -> Dict[str, Any]:
        """Single SQL conditional aggregation over settlements for an incident."""
        stmt = select(
            func.count(Settlement.id).label("settlements_total"),
            func.count(case((Settlement.isolation_status == "isolated", 1))).label("settlements_isolated"),
            func.count(case((Settlement.exposure_status == "potentially_exposed", 1))).label("settlements_exposed"),
            func.count(case((Settlement.isolation_status != "not_analyzed", 1))).label("isolation_analyzed_count"),
        ).where(Settlement.incident_id == incident_id)
        row = self.db.execute(stmt).first()
        if not row:
            return {
                "settlements_total": 0,
                "settlements_isolated": 0,
                "settlements_exposed": 0,
                "has_isolation": False,
            }
        return {
            "settlements_total": int(row[0] or 0),
            "settlements_isolated": int(row[1] or 0),
            "settlements_exposed": int(row[2] or 0),
            "has_isolation": int(row[3] or 0) > 0,
        }

    # --- PostGIS Bulk Flood Exposure Intersections ---
    def has_non_validation_flood_polygons(self, incident_id: str) -> bool:
        stmt = select(FloodPolygon.id).where(
            FloodPolygon.incident_id == incident_id,
            FloodPolygon.data_role != "validation_reference",
            FloodPolygon.geom.is_not(None),
        ).limit(1)
        return self.db.execute(stmt).first() is not None

    def update_flood_exposure_in_postgis(self, incident_id: str) -> Dict[str, Any]:
        """
        Compute all flood-exposure intersections directly in PostGIS using GiST indexes.
        Updates `exposure_status` / `flood_exposed` without touching `field_damage_status`.
        """
        # 1. Infrastructure assets
        asset_pred = intersects_flood_exists(InfrastructureAsset.geom, FloodPolygon, incident_id)
        self.db.execute(
            update(InfrastructureAsset)
            .where(
                InfrastructureAsset.incident_id == incident_id,
                InfrastructureAsset.geom.is_not(None),
            )
            .values(
                exposure_status=case(
                    (asset_pred, "potentially_exposed"),
                    else_="unexposed",
                )
            )
        )

        # 2. Road segments
        road_pred = intersects_flood_exists(RoadSegment.geom, FloodPolygon, incident_id)
        self.db.execute(
            update(RoadSegment)
            .where(
                RoadSegment.incident_id == incident_id,
                RoadSegment.geom.is_not(None),
            )
            .values(flood_exposed=road_pred)
        )

        # 3. Settlements (prefer boundary polygon when present, else point centroid)
        stl_geom = func.coalesce(Settlement.boundary_geom, Settlement.geom)
        stl_pred = intersects_flood_exists(stl_geom, FloodPolygon, incident_id)
        self.db.execute(
            update(Settlement)
            .where(
                Settlement.incident_id == incident_id,
                stl_geom.is_not(None),
            )
            .values(
                exposure_status=case(
                    (stl_pred, "potentially_exposed"),
                    else_="unexposed",
                )
            )
        )

        # Return accurate SQL counts without pulling geometry columns over the wire
        exposed_assets = int(
            self.db.execute(
                select(func.count(InfrastructureAsset.id)).where(
                    InfrastructureAsset.incident_id == incident_id,
                    InfrastructureAsset.exposure_status == "potentially_exposed",
                )
            ).scalar()
            or 0
        )
        road_stats = self.get_road_summary_counts(incident_id)
        stl_stats = self.get_settlement_summary_counts(incident_id)
        return {
            "exposed_assets": exposed_assets,
            "exposed_roads": road_stats["roads_exposed"],
            "exposed_road_km": road_stats["exposed_road_km"],
            "exposed_settlements": stl_stats["settlements_exposed"],
        }

    # --- Spatial Proximity & Bridge Lookup ---
    def find_nearby_assets(
        self,
        incident_id: str,
        lon: float,
        lat: float,
        asset_type: Optional[str] = None,
        radius_m: float = 25_000.0,
        exclude_blocked: bool = True,
        limit: int = 20,
    ) -> List[Dict[str, Any]]:
        """PostGIS proximity + GiST KNN search for infrastructure assets (e.g. hospitals, shelters)."""
        target = point_4326(lon, lat)
        dist_col = geography_distance_m(InfrastructureAsset.geom, target).label("distance_m")
        stmt = (
            select(InfrastructureAsset, dist_col)
            .where(
                InfrastructureAsset.incident_id == incident_id,
                within_distance_m(InfrastructureAsset.geom, target, radius_m),
            )
            .order_by(knn_distance_order(InfrastructureAsset.geom, lon, lat))
            .limit(limit)
        )
        if asset_type:
            stmt = stmt.where(InfrastructureAsset.asset_type == asset_type)
        if exclude_blocked:
            stmt = stmt.where(InfrastructureAsset.operational_status.notin_(["blocked", "destroyed"]))
        return [
            {
                "asset": ast,
                "distance_km": round(float(d_m) / 1000.0, 2) if d_m is not None else None,
            }
            for ast, d_m in self.db.execute(stmt).all()
        ]

    def find_nearby_shelters_with_status(
        self,
        incident_id: str,
        lon: float,
        lat: float,
        radius_m: float = 25_000.0,
        limit: int = 20,
    ) -> List[Dict[str, Any]]:
        """Find nearby open shelters joined with live ShelterStatus capacity/occupancy."""
        target = point_4326(lon, lat)
        dist_col = geography_distance_m(InfrastructureAsset.geom, target).label("distance_m")
        stmt = (
            select(InfrastructureAsset, ShelterStatus, dist_col)
            .outerjoin(ShelterStatus, ShelterStatus.asset_id == InfrastructureAsset.id)
            .where(
                InfrastructureAsset.incident_id == incident_id,
                InfrastructureAsset.asset_type == "shelter",
                InfrastructureAsset.operational_status.notin_(["blocked", "destroyed"]),
                within_distance_m(InfrastructureAsset.geom, target, radius_m),
            )
            .order_by(knn_distance_order(InfrastructureAsset.geom, lon, lat))
            .limit(limit)
        )
        results: List[Dict[str, Any]] = []
        for asset, s_status, d_m in self.db.execute(stmt).all():
            results.append({
                "asset": asset,
                "shelter_status": s_status,
                "distance_km": round(float(d_m) / 1000.0, 2) if d_m is not None else None,
            })
        return results

    def find_bridge_roads_near_asset(
        self,
        incident_id: str,
        bridge_asset: InfrastructureAsset,
        radius_m: float = 1_100.0,
    ) -> List[RoadSegment]:
        """Find bridge RoadSegments matching a bridge InfrastructureAsset via PostGIS ST_DWithin."""
        if is_postgresql_session(self.db) and bridge_asset.geom is not None:
            stmt = select(RoadSegment).where(
                RoadSegment.incident_id == incident_id,
                RoadSegment.is_bridge.is_(True),
                (RoadSegment.name == bridge_asset.name)
                | within_distance_m(RoadSegment.geom, bridge_asset.geom, radius_m),
            )
            return list(self.db.execute(stmt).scalars().all())

        # Safe fallback for non-PostGIS mock sessions
        from geoalchemy2.shape import to_shape

        bridge_pt = to_shape(bridge_asset.geom).centroid if bridge_asset.geom is not None else None
        candidates = self.db.execute(
            select(RoadSegment).where(
                RoadSegment.incident_id == incident_id,
                RoadSegment.is_bridge.is_(True),
            )
        ).scalars().all()
        matched: List[RoadSegment] = []
        for br in candidates:
            if br.name == bridge_asset.name:
                matched.append(br)
            elif bridge_pt is not None and br.geom is not None and to_shape(br.geom).distance(bridge_pt) < 0.01:
                matched.append(br)
        return matched

    # --- Latest Provenance Records ---
    def get_latest_flood_result(self, incident_id: str) -> Optional[FloodResult]:
        return self.db.execute(
            select(FloodResult)
            .where(FloodResult.incident_id == incident_id)
            .order_by(FloodResult.processing_timestamp.desc())
            .limit(1)
        ).scalars().first()

    def get_latest_population_exposure(self, incident_id: str) -> Optional[PopulationExposure]:
        return self.db.execute(
            select(PopulationExposure)
            .where(PopulationExposure.incident_id == incident_id)
            .order_by(PopulationExposure.processing_timestamp.desc())
            .limit(1)
        ).scalars().first()

    def list_existing_osm_ids(self, incident_id: str) -> Tuple[set[str], set[str], set[str]]:
        road_osm = {
            r[0]
            for r in self.db.execute(
                select(RoadSegment.osm_id).where(
                    RoadSegment.incident_id == incident_id,
                    RoadSegment.osm_id.is_not(None),
                )
            ).all()
        }
        asset_osm = {
            r[0]
            for r in self.db.execute(
                select(InfrastructureAsset.osm_id).where(
                    InfrastructureAsset.incident_id == incident_id,
                    InfrastructureAsset.osm_id.is_not(None),
                )
            ).all()
        }
        stl_osm = {
            r[0]
            for r in self.db.execute(
                select(Settlement.osm_id).where(
                    Settlement.incident_id == incident_id,
                    Settlement.osm_id.is_not(None),
                )
            ).all()
        }
        return road_osm, asset_osm, stl_osm
