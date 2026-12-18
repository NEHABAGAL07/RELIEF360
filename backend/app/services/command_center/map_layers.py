from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.geospatial import (
    FloodPolygon,
    FloodResult,
    InfrastructureAsset,
    PopulationExposure,
    SatelliteScene,
    Settlement,
    VulnerabilityAssessment,
)
from app.models.incident import DisasterIncident, Place
from app.models.operations import RescueMission, RescueTeam
from app.services.command_center.common import format_location, load_scoped_incidents, to_utc
from app.services.geometry_utils import geom_to_bbox, geom_to_centroid_lonlat, geom_to_geojson


def _filter_incidents(
    incidents: List[DisasterIncident],
    hazard: Optional[str],
    severity: Optional[str],
    state: Optional[str],
    q: Optional[str],
) -> List[DisasterIncident]:
    filtered: List[DisasterIncident] = []
    q_norm = q.strip().lower() if q else ""
    state_norm = state.strip().lower() if state else ""
    for inc in incidents:
        if hazard and inc.hazard_type.lower() != hazard.lower():
            continue
        if severity and (inc.severity or "").lower() != severity.lower():
            continue
        if state_norm and state_norm not in (inc.state or "").lower():
            continue
        if q_norm:
            haystack = " ".join([
                inc.name or "",
                inc.state or "",
                inc.district or "",
                " ".join(inc.place_names or []),
            ]).lower()
            if q_norm not in haystack:
                continue
        filtered.append(inc)
    return filtered


def compute_national_map_layers(
    db: Session,
    include_demo: bool = True,
    hazard: Optional[str] = None,
    severity: Optional[str] = None,
    state: Optional[str] = None,
    q: Optional[str] = None,
    simplified_flood_loader: Optional[Callable[[List[str]], List[Dict[str, Any]]]] = None,
    settings_fn: Callable[[], Any] = get_settings,
) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    incidents = load_scoped_incidents(db, include_demo=include_demo, active_only=False)
    filtered = _filter_incidents(incidents, hazard=hazard, severity=severity, state=state, q=q)
    inc_ids = [i.id for i in filtered]

    missions_by_inc: Dict[str, List[RescueMission]] = {}
    teams_by_inc: Dict[str, List[RescueTeam]] = {}
    flood_by_inc: Dict[str, FloodResult] = {}
    pop_by_inc: Dict[str, PopulationExposure] = {}

    if inc_ids:
        for m in db.execute(select(RescueMission).where(RescueMission.incident_id.in_(inc_ids))).scalars().all():
            missions_by_inc.setdefault(m.incident_id, []).append(m)
        for t in db.execute(select(RescueTeam).where(RescueTeam.incident_id.in_(inc_ids))).scalars().all():
            teams_by_inc.setdefault(t.incident_id, []).append(t)
        for fr in db.execute(
            select(FloodResult)
            .where(FloodResult.incident_id.in_(inc_ids))
            .order_by(desc(FloodResult.processing_timestamp))
        ).scalars().all():
            if fr.incident_id not in flood_by_inc:
                flood_by_inc[fr.incident_id] = fr
        for pop in db.execute(
            select(PopulationExposure)
            .where(PopulationExposure.incident_id.in_(inc_ids))
            .order_by(desc(PopulationExposure.processing_timestamp))
        ).scalars().all():
            if pop.incident_id not in pop_by_inc:
                pop_by_inc[pop.incident_id] = pop

    disaster_features: List[Dict[str, Any]] = []
    cyclone_features: List[Dict[str, Any]] = []
    earthquake_features: List[Dict[str, Any]] = []
    landslide_features: List[Dict[str, Any]] = []
    fire_features: List[Dict[str, Any]] = []
    area_features: List[Dict[str, Any]] = []

    for inc in filtered:
        coords = geom_to_centroid_lonlat(inc.centroid_geom)
        if coords is None and inc.affected_area_geom is not None:
            coords = geom_to_centroid_lonlat(inc.affected_area_geom)
        if coords is None:
            continue

        pop = pop_by_inc.get(inc.id)
        fres = flood_by_inc.get(inc.id)
        inc_missions = missions_by_inc.get(inc.id, [])
        inc_teams = teams_by_inc.get(inc.id, [])
        src_org = inc.sources[0].source_organization if inc.sources else "RESQ-X Registry"
        ver_status = (
            inc.sources[0].official_verification_status
            if inc.sources
            else ("demo" if inc.is_demo else "unverified")
        )

        feat = {
            "type": "Feature",
            "id": inc.id,
            "geometry": {"type": "Point", "coordinates": coords},
            "properties": {
                "id": inc.id,
                "feature_type": "incident",
                "name": inc.name,
                "hazard_type": inc.hazard_type,
                "severity": (inc.severity or "unknown").lower(),
                "status": inc.status,
                "mode": inc.mode,
                "state": inc.state,
                "district": inc.district,
                "location": format_location(inc.state, inc.district, inc.place_names, inc.country),
                "reported_at": (to_utc(inc.start_date or inc.created_at) or now).isoformat(),
                "updated_at": (to_utc(inc.updated_at) or now).isoformat(),
                "source_data": src_org,
                "verification_status": ver_status,
                "affected_population": pop.total_exposed if pop and pop.status == "completed" else None,
                "population_status": pop.status if pop else "unavailable",
                "coordinates": coords,
                "bbox": geom_to_bbox(inc.affected_area_geom),
                "flood_area_km2": fres.total_area_km2 if fres else None,
                "active_missions_count": sum(1 for m in inc_missions if m.status != "completed"),
                "rescue_teams_count": len(inc_teams),
                "missions_summary": [
                    {"id": m.id, "title": m.title, "status": m.status, "priority": m.priority_level}
                    for m in inc_missions[:4]
                ],
                "is_demo": inc.is_demo,
                "data_role": inc.data_role,
            },
        }
        disaster_features.append(feat)
        hz = (inc.hazard_type or "unknown").lower()
        if hz == "cyclone":
            cyclone_features.append(feat)
        elif hz == "earthquake":
            earthquake_features.append(feat)
        elif hz == "landslide":
            landslide_features.append(feat)
        elif hz in ("wildfire", "fire"):
            fire_features.append(feat)

        if inc.affected_area_geom is not None:
            gj = geom_to_geojson(inc.affected_area_geom)
            if gj:
                area_features.append({
                    "type": "Feature",
                    "id": f"area_{inc.id}",
                    "geometry": gj,
                    "properties": {
                        "id": inc.id,
                        "feature_type": "incident_boundary",
                        "name": inc.name,
                        "hazard_type": inc.hazard_type,
                        "severity": (inc.severity or "unknown").lower(),
                        "is_demo": inc.is_demo,
                    },
                })

    flood_features: List[Dict[str, Any]] = []
    if inc_ids:
        if simplified_flood_loader is not None:
            flood_features.extend(simplified_flood_loader(inc_ids))
        else:
            for fp in db.execute(
                select(FloodPolygon).where(
                    FloodPolygon.incident_id.in_(inc_ids),
                    FloodPolygon.data_role != "validation_reference",
                )
            ).scalars().all():
                gj = geom_to_geojson(fp.geom)
                if gj:
                    flood_features.append({
                        "type": "Feature",
                        "id": fp.id,
                        "geometry": gj,
                        "properties": {
                            "id": fp.id,
                            "incident_id": fp.incident_id,
                            "feature_type": "flood_polygon",
                            "name": f"Flood Extent ({fp.severity_class or 'mapped'})",
                            "severity_class": fp.severity_class,
                            "area_km2": fp.area_km2,
                            "source_data": fp.source_data,
                            "is_demo": fp.is_demo,
                            "data_role": fp.data_role,
                        },
                    })

    vuln_stmt = select(VulnerabilityAssessment)
    if not include_demo:
        vuln_stmt = vuln_stmt.where(VulnerabilityAssessment.is_demo.is_(False))
    for v in db.execute(vuln_stmt).scalars().all():
        gj = geom_to_geojson(v.geom)
        if gj:
            flood_features.append({
                "type": "Feature",
                "id": v.id,
                "geometry": gj,
                "properties": {
                    "id": v.id,
                    "incident_id": v.incident_id,
                    "feature_type": "vulnerability_zone",
                    "name": v.region_name,
                    "severity_class": v.susceptibility_level,
                    "source_data": v.source_data,
                    "is_demo": v.is_demo,
                    "data_role": v.data_role,
                },
            })

    rescue_features: List[Dict[str, Any]] = []
    hospital_features: List[Dict[str, Any]] = []
    shelter_features: List[Dict[str, Any]] = []
    pop_features: List[Dict[str, Any]] = []

    if inc_ids:
        for team in db.execute(select(RescueTeam).where(RescueTeam.incident_id.in_(inc_ids))).scalars().all():
            gj = geom_to_geojson(team.current_geom)
            if gj:
                rescue_features.append({
                    "type": "Feature",
                    "id": team.id,
                    "geometry": gj,
                    "properties": {
                        "id": team.id,
                        "incident_id": team.incident_id,
                        "feature_type": "rescue_team",
                        "name": team.name,
                        "team_type": team.team_type,
                        "status": team.status,
                        "capacity": team.capacity,
                        "updated_at": (to_utc(team.updated_at) or now).isoformat(),
                        "is_demo": team.is_demo,
                    },
                })

        for ast in db.execute(
            select(InfrastructureAsset).where(
                InfrastructureAsset.incident_id.in_(inc_ids),
                InfrastructureAsset.asset_type.in_(["hospital", "shelter"]),
            )
        ).scalars().all():
            gj = geom_to_geojson(ast.geom)
            if not gj:
                continue
            feat = {
                "type": "Feature",
                "id": ast.id,
                "geometry": gj,
                "properties": {
                    "id": ast.id,
                    "incident_id": ast.incident_id,
                    "feature_type": ast.asset_type,
                    "name": ast.name,
                    "operational_status": ast.operational_status,
                    "exposure_status": ast.exposure_status,
                    "source_data": ast.source_data,
                    "attributes": ast.attributes or {},
                    "is_demo": ast.is_demo,
                },
            }
            if ast.asset_type == "hospital":
                hospital_features.append(feat)
            else:
                shelter_features.append(feat)

        for stl in db.execute(select(Settlement).where(Settlement.incident_id.in_(inc_ids))).scalars().all():
            if stl.exposure_status != "potentially_exposed" and stl.population_estimate is None:
                continue
            gj = geom_to_geojson(stl.geom)
            if gj:
                pop_features.append({
                    "type": "Feature",
                    "id": f"pop_stl_{stl.id}",
                    "geometry": gj,
                    "properties": {
                        "id": stl.id,
                        "incident_id": stl.incident_id,
                        "feature_type": "settlement",
                        "name": stl.name,
                        "exposure_status": stl.exposure_status,
                        "isolation_status": stl.isolation_status,
                        "population_estimate": stl.population_estimate,
                        "is_demo": stl.is_demo,
                    },
                })

    boundary_features = list(area_features)
    for plc in db.execute(select(Place).where(Place.boundary_geom.is_not(None)).limit(100)).scalars().all():
        gj = geom_to_geojson(plc.boundary_geom)
        if gj:
            boundary_features.append({
                "type": "Feature",
                "id": plc.id,
                "geometry": gj,
                "properties": {
                    "id": plc.id,
                    "feature_type": "admin_boundary",
                    "name": plc.name,
                    "state": plc.state,
                    "district": plc.district,
                    "source_data": plc.attribution,
                    "is_demo": False,
                },
            })

    sat_features: List[Dict[str, Any]] = []
    latest_scene: Optional[SatelliteScene] = None
    scene_stmt = select(SatelliteScene).order_by(desc(SatelliteScene.acquisition_time))
    if not include_demo:
        scene_stmt = scene_stmt.where(SatelliteScene.is_demo.is_(False))
    for scn in db.execute(scene_stmt.limit(20)).scalars().all():
        if latest_scene is None:
            latest_scene = scn
        gj = geom_to_geojson(scn.bbox_geom)
        if gj:
            sat_features.append({
                "type": "Feature",
                "id": scn.id,
                "geometry": gj,
                "properties": {
                    "id": scn.id,
                    "incident_id": scn.incident_id,
                    "feature_type": "satellite_scene",
                    "name": f"{scn.sensor} ({scn.role})",
                    "acquisition_time": (to_utc(scn.acquisition_time) or scn.created_at).isoformat(),
                    "provider": scn.provider,
                    "is_demo": scn.is_demo,
                },
            })

    def _fc(layer_id: str, feats: List[Dict[str, Any]], attr: str) -> Dict[str, Any]:
        return {
            "type": "FeatureCollection",
            "layer": layer_id,
            "status": "available" if feats else "empty",
            "source_attribution": attr,
            "features": feats,
        }

    return {
        "generated_at": now,
        "default_center": [78.9629, 22.5937],
        "default_zoom": 4.3,
        "boundaries_available": len(boundary_features) > 0,
        "boundaries_notice": (
            f"{len(boundary_features)} PostGIS incident/place boundary polygon(s) loaded."
            if boundary_features
            else "No state/district boundary polygons loaded in PostGIS yet."
        ),
        "observation_summary": {
            "available": latest_scene is not None,
            "last_observation_time": (
                to_utc(latest_scene.acquisition_time or latest_scene.created_at) if latest_scene else None
            ),
            "sensor": latest_scene.sensor if latest_scene else None,
            "provider": latest_scene.provider if latest_scene else settings_fn().satellite_provider,
            "is_demo": latest_scene.is_demo if latest_scene else False,
            "notice": (
                "DEMO sample satellite observation (not live feed)."
                if latest_scene and latest_scene.is_demo
                else f"Latest recorded {latest_scene.sensor} scene."
                if latest_scene
                else "No satellite observations recorded yet."
            ),
        },
        "layers": {
            "active_disasters": _fc("active_disasters", disaster_features, "RESQ-X Incident Registry"),
            "flood_risk": _fc("flood_risk", flood_features, "RESQ-X Flood & Terrain Susceptibility"),
            "cyclone_alerts": _fc("cyclone_alerts", cyclone_features, "RESQ-X Cyclone Monitor"),
            "earthquake_activity": _fc("earthquake_activity", earthquake_features, "USGS / Official Seismic Feed"),
            "landslide_risk": _fc("landslide_risk", landslide_features, "RESQ-X Landslide Registry"),
            "fire_incidents": _fc("fire_incidents", fire_features, "RESQ-X Wildfire Registry"),
            "rescue_locations": _fc("rescue_locations", rescue_features, "RESQ-X Operations"),
            "relief_shelters": _fc("relief_shelters", shelter_features, "OpenStreetMap / Operations"),
            "hospitals": _fc("hospitals", hospital_features, "OpenStreetMap / Operations"),
            "population_exposure": _fc("population_exposure", pop_features, "Settlement Exposure & WorldPop/GPW"),
            "admin_boundaries": _fc("admin_boundaries", boundary_features, "PostGIS Incident & Place Boundaries"),
            "satellite_footprints": _fc("satellite_footprints", sat_features, "CDSE / Satellite Catalogue"),
        },
    }
