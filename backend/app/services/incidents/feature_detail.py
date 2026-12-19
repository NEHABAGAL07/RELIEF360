from typing import Optional
from sqlalchemy.orm import Session

from app.models.geospatial import (
    FloodPolygon,
    InfrastructureAsset,
    RoadSegment,
    Settlement,
)
from app.models.incident import DisasterIncident
from app.models.operations import RescueRoute, RescueTeam
from app.schemas.incident import FeatureDetailOut
from app.services.geometry_utils import geom_to_geojson
from app.services.incidents.hazard_footprints import build_affected_area_feature


def get_feature_detail(
    db: Session,
    incident_id: str,
    feature_type: str,
    feature_id: str,
) -> Optional[FeatureDetailOut]:
    if feature_type in ("building", "hospital", "shelter", "bridge", "school", "government", "critical_infra", "infrastructure"):
        obj = db.get(InfrastructureAsset, feature_id)
        if not obj or obj.incident_id != incident_id:
            return None
        return FeatureDetailOut(
            id=obj.id,
            feature_type=obj.asset_type,
            incident_id=obj.incident_id,
            name=obj.name,
            properties={
                "osm_id": obj.osm_id,
                "exposure_status": obj.exposure_status,
                "field_damage_status": obj.field_damage_status,
                "operational_status": obj.operational_status,
                **(obj.attributes or {}),
            },
            geometry=geom_to_geojson(obj.geom),
            source_data=obj.source_data,
            data_role="demo" if obj.is_demo else "official_reported",
            is_demo=obj.is_demo,
            confidence=obj.confidence,
            timestamp=obj.created_at,
            limitations="Satellite exposure does not confirm structural damage; requires field inspection.",
        )

    if feature_type == "settlement":
        obj = db.get(Settlement, feature_id)
        if not obj or obj.incident_id != incident_id:
            return None
        return FeatureDetailOut(
            id=obj.id,
            feature_type="settlement",
            incident_id=obj.incident_id,
            name=obj.name,
            properties={
                "settlement_type": obj.settlement_type,
                "exposure_status": obj.exposure_status,
                "isolation_status": obj.isolation_status,
                "population_estimate": obj.population_estimate if obj.population_estimate is not None else "Unavailable",
                "population_methodology": obj.population_methodology or "No permitted population dataset attached",
                "priority_score": obj.priority_score,
            },
            geometry=geom_to_geojson(obj.geom),
            source_data=obj.source_data,
            data_role="demo" if obj.is_demo else "model_estimate",
            is_demo=obj.is_demo,
        )

    if feature_type == "road":
        obj = db.get(RoadSegment, feature_id)
        if not obj or obj.incident_id != incident_id:
            return None
        return FeatureDetailOut(
            id=obj.id,
            feature_type="road",
            incident_id=obj.incident_id,
            name=obj.name or "Unnamed Road Segment",
            properties={
                "osm_id": obj.osm_id,
                "highway_type": obj.highway_type,
                "length_m": obj.length_m,
                "max_speed_kmh": obj.max_speed_kmh,
                "is_bridge": obj.is_bridge,
                "flood_exposed": obj.flood_exposed,
                "operational_status": obj.operational_status,
            },
            geometry=geom_to_geojson(obj.geom),
            source_data=obj.source_data,
            data_role="demo" if obj.is_demo else "official_reported",
            is_demo=obj.is_demo,
        )

    if feature_type == "flood_polygon":
        obj = db.get(FloodPolygon, feature_id)
        if not obj or obj.incident_id != incident_id or obj.data_role == "validation_reference":
            return None
        return FeatureDetailOut(
            id=obj.id,
            feature_type="flood_polygon",
            incident_id=obj.incident_id,
            name=f"Flood Extent Polygon ({obj.severity_class or 'mapped'})",
            properties={
                "area_km2": obj.area_km2,
                "severity_class": obj.severity_class,
                "pipeline_version": obj.pipeline_version,
            },
            geometry=geom_to_geojson(obj.geom),
            source_data=obj.source_data,
            data_role=obj.data_role,
            is_demo=obj.is_demo,
            confidence=obj.confidence,
            timestamp=obj.processing_timestamp,
        )

    if feature_type == "rescue_team":
        obj = db.get(RescueTeam, feature_id)
        if not obj or obj.incident_id != incident_id:
            return None
        return FeatureDetailOut(
            id=obj.id,
            feature_type="rescue_team",
            incident_id=obj.incident_id,
            name=obj.name,
            properties={
                "team_type": obj.team_type,
                "status": obj.status,
                "capacity": obj.capacity,
            },
            geometry=geom_to_geojson(obj.current_geom),
            source_data="RELIEF360 Operations",
            data_role="demo" if obj.is_demo else "field_confirmed",
            is_demo=obj.is_demo,
            timestamp=obj.updated_at,
        )

    if feature_type == "rescue_route":
        obj = db.get(RescueRoute, feature_id)
        if not obj or obj.incident_id != incident_id:
            return None
        return FeatureDetailOut(
            id=obj.id,
            feature_type="rescue_route",
            incident_id=obj.incident_id,
            name=f"{obj.origin_name} → {obj.destination_name}",
            properties={
                "route_kind": obj.route_kind,
                "status": obj.status,
                "distance_km": obj.distance_km,
                "estimated_time_min": obj.estimated_time_min,
                "assumptions": obj.assumptions,
                "algorithm_version": obj.algorithm_version,
                "graph_version": obj.graph_version,
            },
            geometry=geom_to_geojson(obj.geom),
            source_data="RELIEF360 Routing Engine",
            data_role="demo" if obj.is_demo else "model_estimate",
            is_demo=obj.is_demo,
            timestamp=obj.created_at,
        )

    if feature_type in ("incident_boundary", "affected_area"):
        inc = db.get(DisasterIncident, feature_id)
        if not inc or inc.id != incident_id:
            return None
        gj = geom_to_geojson(inc.affected_area_geom)
        enriched = build_affected_area_feature(inc, gj)
        props = enriched["properties"] if enriched else {}
        return FeatureDetailOut(
            id=inc.id,
            feature_type="incident_boundary",
            incident_id=inc.id,
            name=inc.name,
            properties={
                "hazard_type": inc.hazard_type,
                "severity": inc.severity,
                "status": inc.status,
                "area_km2": props.get("area_km2"),
                "boundary_precision": props.get("boundary_precision"),
                "is_estimated_boundary": props.get("is_estimated_boundary"),
                "state": inc.state,
                "district": inc.district,
                "place_names": inc.place_names,
                "annotations": props.get("annotations"),
            },
            geometry=gj,
            source_data=props.get("source_data", "RELIEF360 Incident Registry"),
            data_role=inc.data_role or ("demo" if inc.is_demo else "historical_reference"),
            is_demo=inc.is_demo,
            confidence=inc.confidence,
            timestamp=inc.start_date or inc.updated_at,
            limitations=props.get("limitations") or inc.limitations,
        )

    return None
