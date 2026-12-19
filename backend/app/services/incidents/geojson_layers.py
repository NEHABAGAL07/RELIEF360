from typing import Any, Dict, List, Optional
from geoalchemy2.functions import ST_Intersects, ST_MakeEnvelope
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.geospatial import (
    FloodPolygon,
    InfrastructureAsset,
    RoadSegment,
    Settlement,
    VulnerabilityAssessment,
)
from app.models.incident import DisasterIncident
from app.models.operations import RescueRoute, RescueTeam
from app.schemas.incident import GeoJSONFeatureCollection
from app.services.geometry_utils import geom_to_geojson, parse_bbox_param, simplify_geom_geojson


def get_layer_geojson(
    db: Session,
    incident_id: str,
    layer_name: str,
    bbox: Optional[str] = None,
    limit: int = 2000,
    simplify: Optional[float] = None,
) -> Optional[GeoJSONFeatureCollection]:
    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        return None

    env = None
    if bbox:
        minx, miny, maxx, maxy = parse_bbox_param(bbox)
        env = ST_MakeEnvelope(minx, miny, maxx, maxy, 4326)

    features: List[Dict[str, Any]] = []
    source_attr = "RELIEF360"
    data_role = "demo" if inc.is_demo else "official_reported"
    status = "available"

    if layer_name in ("flood", "flood_severity"):
        stmt = select(FloodPolygon).where(
            FloodPolygon.incident_id == incident_id,
            FloodPolygon.data_role != "validation_reference",
        )
        if env is not None:
            stmt = stmt.where(ST_Intersects(FloodPolygon.geom, env))
        rows = db.execute(stmt.limit(limit)).scalars().all()
        if not rows:
            status = "empty"
        source_attr = rows[0].source_data if rows else "No flood analysis completed"
        data_role = "demo" if inc.is_demo else "model_estimate"
        for r in rows:
            features.append({
                "type": "Feature",
                "id": r.id,
                "geometry": simplify_geom_geojson(r.geom, simplify),
                "properties": {
                    "id": r.id,
                    "feature_type": "flood_polygon",
                    "name": f"Flood Zone ({r.severity_class or 'unclassified'})",
                    "area_km2": r.area_km2,
                    "severity_class": r.severity_class,
                    "confidence": r.confidence,
                    "source_data": r.source_data,
                    "pipeline_version": r.pipeline_version,
                    "processing_timestamp": r.processing_timestamp.isoformat(),
                    "is_demo": r.is_demo,
                    "data_role": r.data_role,
                },
            })

    elif layer_name in ("buildings", "affected_buildings", "bridges", "hospitals", "shelters", "schools", "government", "critical_infra"):
        type_map = {
            "buildings": "building",
            "affected_buildings": "building",
            "bridges": "bridge",
            "hospitals": "hospital",
            "shelters": "shelter",
            "schools": "school",
            "government": "government",
            "critical_infra": "critical_infra",
        }
        stmt = select(InfrastructureAsset).where(
            InfrastructureAsset.incident_id == incident_id,
            InfrastructureAsset.asset_type == type_map[layer_name],
        )
        if layer_name == "affected_buildings":
            stmt = stmt.where(InfrastructureAsset.exposure_status == "potentially_exposed")
        if env is not None:
            stmt = stmt.where(ST_Intersects(InfrastructureAsset.geom, env))
        rows = db.execute(stmt.limit(limit)).scalars().all()
        if not rows:
            status = "empty"
        source_attr = rows[0].source_data if rows else "OpenStreetMap (ODbL)"
        for r in rows:
            features.append({
                "type": "Feature",
                "id": r.id,
                "geometry": geom_to_geojson(r.geom),
                "properties": {
                    "id": r.id,
                    "feature_type": r.asset_type,
                    "name": r.name,
                    "osm_id": r.osm_id,
                    "exposure_status": r.exposure_status,
                    "field_damage_status": r.field_damage_status,
                    "operational_status": r.operational_status,
                    "confidence": r.confidence,
                    "source_data": r.source_data,
                    "is_demo": r.is_demo,
                },
            })

    elif layer_name in ("roads", "blocked_roads"):
        stmt = select(RoadSegment).where(RoadSegment.incident_id == incident_id)
        if layer_name == "blocked_roads":
            stmt = stmt.where(RoadSegment.operational_status.in_(["blocked", "destroyed"]))
        if env is not None:
            stmt = stmt.where(ST_Intersects(RoadSegment.geom, env))
        rows = db.execute(stmt.limit(limit)).scalars().all()
        if not rows:
            status = "empty"
        source_attr = rows[0].source_data if rows else "OpenStreetMap (ODbL)"
        for r in rows:
            features.append({
                "type": "Feature",
                "id": r.id,
                "geometry": simplify_geom_geojson(r.geom, simplify),
                "properties": {
                    "id": r.id,
                    "feature_type": "road",
                    "name": r.name or "Unnamed Road",
                    "highway_type": r.highway_type,
                    "length_m": r.length_m,
                    "max_speed_kmh": r.max_speed_kmh,
                    "is_bridge": r.is_bridge,
                    "flood_exposed": r.flood_exposed,
                    "operational_status": r.operational_status,
                    "source_data": r.source_data,
                    "is_demo": r.is_demo,
                },
            })

    elif layer_name in ("settlements", "isolated_settlements"):
        stmt = select(Settlement).where(Settlement.incident_id == incident_id)
        if layer_name == "isolated_settlements":
            stmt = stmt.where(Settlement.isolation_status == "isolated")
        if env is not None:
            stmt = stmt.where(ST_Intersects(Settlement.geom, env))
        rows = db.execute(stmt).scalars().all()
        if not rows:
            status = "empty"
        source_attr = rows[0].source_data if rows else "OpenStreetMap (ODbL)"
        for r in rows:
            features.append({
                "type": "Feature",
                "id": r.id,
                "geometry": geom_to_geojson(r.geom),
                "properties": {
                    "id": r.id,
                    "feature_type": "settlement",
                    "name": r.name,
                    "settlement_type": r.settlement_type,
                    "exposure_status": r.exposure_status,
                    "isolation_status": r.isolation_status,
                    "population_estimate": r.population_estimate,
                    "priority_score": r.priority_score,
                    "source_data": r.source_data,
                    "is_demo": r.is_demo,
                },
            })

    elif layer_name == "rescue_teams":
        stmt = select(RescueTeam).where(RescueTeam.incident_id == incident_id)
        rows = db.execute(stmt).scalars().all()
        if not rows:
            status = "empty"
        for r in rows:
            if r.current_geom is None:
                continue
            features.append({
                "type": "Feature",
                "id": r.id,
                "geometry": geom_to_geojson(r.current_geom),
                "properties": {
                    "id": r.id,
                    "feature_type": "rescue_team",
                    "name": r.name,
                    "team_type": r.team_type,
                    "status": r.status,
                    "capacity": r.capacity,
                    "is_demo": r.is_demo,
                },
            })

    elif layer_name in ("rescue_routes", "alternate_routes"):
        kind = "alternate" if layer_name == "alternate_routes" else "primary"
        stmt = select(RescueRoute).where(
            RescueRoute.incident_id == incident_id,
            RescueRoute.route_kind == kind,
            RescueRoute.status == "feasible",
        )
        rows = db.execute(stmt).scalars().all()
        if not rows:
            status = "empty"
        for r in rows:
            if r.geom is None:
                continue
            features.append({
                "type": "Feature",
                "id": r.id,
                "geometry": geom_to_geojson(r.geom),
                "properties": {
                    "id": r.id,
                    "feature_type": "rescue_route",
                    "name": f"{r.origin_name} → {r.destination_name}",
                    "route_kind": r.route_kind,
                    "status": r.status,
                    "distance_km": r.distance_km,
                    "estimated_time_min": r.estimated_time_min,
                    "algorithm_version": r.algorithm_version,
                    "is_demo": r.is_demo,
                },
            })

    elif layer_name == "vulnerability":
        stmt = select(VulnerabilityAssessment).where(
            or_(
                VulnerabilityAssessment.incident_id == incident_id,
                VulnerabilityAssessment.incident_id.is_(None),
            )
        )
        if env is not None:
            stmt = stmt.where(ST_Intersects(VulnerabilityAssessment.geom, env))
        rows = db.execute(stmt).scalars().all()
        if not rows:
            status = "empty"
        source_attr = rows[0].source_data if rows else "Copernicus DEM"
        for r in rows:
            features.append({
                "type": "Feature",
                "id": r.id,
                "geometry": geom_to_geojson(r.geom),
                "properties": {
                    "id": r.id,
                    "feature_type": "vulnerability_zone",
                    "name": f"{r.region_name} ({r.susceptibility_level} susceptibility)",
                    "susceptibility_level": r.susceptibility_level,
                    "mean_elevation_m": r.mean_elevation_m,
                    "mean_slope_deg": r.mean_slope_deg,
                    "methodology": r.methodology,
                    "limitations": r.limitations,
                    "source_data": r.source_data,
                    "is_demo": r.is_demo,
                },
            })
    elif layer_name in ("affected_area", "affected_areas", "incident_boundary"):
        from app.services.incidents.hazard_footprints import build_affected_area_feature

        data_role = inc.data_role or ("demo" if inc.is_demo else "historical_reference")
        source_attr = (
            f"{inc.sources[0].source_organization} ({inc.sources[0].external_ref})"
            if inc.sources
            else "RELIEF360 Incident Boundary"
        )
        gj = geom_to_geojson(inc.affected_area_geom)
        feat = build_affected_area_feature(inc, gj)
        if feat:
            features.append(feat)
        else:
            status = "unavailable"
    else:
        raise ValueError(f"Unsupported layer '{layer_name}'.")

    return GeoJSONFeatureCollection(
        layer=layer_name,
        incident_id=incident_id,
        is_demo=inc.is_demo,
        data_role=data_role,
        status=status,
        source_attribution=source_attr,
        features=features,
    )
