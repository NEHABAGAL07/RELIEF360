from datetime import datetime, timezone
import hashlib
import re
from typing import Any, Callable, Dict, List, Optional
from geoalchemy2.shape import to_shape
from pyproj import Geod
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.geospatial import (
    FloodResult,
    InfrastructureAsset,
    RoadSegment,
    Settlement,
    VulnerabilityAssessment,
)
from app.models.incident import AppNotification, AuditLog, DisasterIncident, new_id
from app.models.operations import FieldReport, OfficialAlert, RescueMission, RescueTeam
from app.providers.satellite import get_cdse_availability_status
from app.services import (
    connectivity_service,
    field_report_service,
    flood_analysis_service,
    incident_service,
    infrastructure_service,
    mission_service,
    preparedness_service,
    priority_service,
    report_service,
    resource_service,
    route_service,
    satellite_pipeline_service,
    watch_service,
)
from app.services.geometry_utils import geom_to_centroid_lonlat

_GEOD = Geod(ellps="WGS84")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _tool_envelope(
    tool_name: str,
    status: str,
    summary: str,
    source: str,
    data: Any,
    freshness_timestamp: Optional[str] = None,
    is_demo: bool = False,
    unavailable_reason: Optional[str] = None,
) -> Dict[str, Any]:
    return {
        "tool_name": tool_name,
        "status": status,
        "summary": summary,
        "source": source,
        "freshness_timestamp": freshness_timestamp or _now_iso(),
        "is_demo": is_demo,
        "unavailable_reason": unavailable_reason,
        "data": data,
    }


def tool_get_incident_details(
    db: Session, incident_id: Optional[str] = None, **_kwargs: Any
) -> Dict[str, Any]:
    if not incident_id:
        return _tool_envelope(
            "get_incident_details",
            "unavailable",
            "No incident selected.",
            "DisasterIncident",
            {},
            unavailable_reason="Specify or select an active incident.",
        )
    inc = incident_service.get_incident(db, incident_id)
    if not inc:
        return _tool_envelope(
            "get_incident_details",
            "unavailable",
            f"Incident {incident_id} not found.",
            "DisasterIncident",
            {},
            unavailable_reason="Incident ID does not exist.",
        )
    avail = incident_service.get_data_availability(db, incident_id)
    payload = inc.model_dump(mode="json")
    payload["data_availability"] = avail.model_dump(mode="json") if avail else {}
    return _tool_envelope(
        "get_incident_details",
        "ok",
        f"{inc.name} ({inc.hazard_type}, severity={inc.severity or 'Unspecified'}, status={inc.status}).",
        "RESQ-X Incident Registry",
        payload,
        freshness_timestamp=inc.updated_at.isoformat(),
        is_demo=inc.is_demo,
    )


def tool_get_active_disaster_alerts(
    db: Session, incident_id: Optional[str] = None, params: Optional[Dict[str, Any]] = None, **_kwargs: Any
) -> Dict[str, Any]:
    alerts = watch_service.list_official_alerts(
        db,
        hazard=(params or {}).get("hazard"),
        severity=(params or {}).get("severity"),
        incident_id=incident_id,
        limit=25,
    )
    if not alerts and incident_id:
        alerts = watch_service.list_official_alerts(db, limit=15)
    sources = watch_service.list_provider_statuses(db)
    freshness = next((a["retrieved_at"] for a in alerts if a.get("retrieved_at")), None)
    return _tool_envelope(
        "get_active_disaster_alerts",
        "ok" if alerts else "unavailable",
        f"{len(alerts)} official alert(s) found.",
        "Disaster Watch (NDMA/SACHET, GDACS, USGS, IMD, CWC)",
        {"alerts": alerts, "provider_statuses": sources},
        freshness_timestamp=freshness,
        unavailable_reason=None if alerts else "No official disaster bulletins ingested for this scope yet.",
    )


def tool_get_national_intelligence(
    db: Session, incident_id: Optional[str] = None, params: Optional[Dict[str, Any]] = None, **_kwargs: Any
) -> Dict[str, Any]:
    include_demo = bool((params or {}).get("include_demo", True))
    intel = priority_service.compute_national_intelligence(
        db, include_demo=include_demo, incident_id=incident_id
    )
    return _tool_envelope(
        "get_national_intelligence",
        "ok" if intel["total_items"] > 0 else "unavailable",
        f"{intel['total_items']} intelligence item(s) prioritized deterministically.",
        "RESQ-X Multi-Signal Priority Engine",
        intel,
        freshness_timestamp=intel["generated_at"].isoformat(),
        is_demo=any(it.get("is_demo") for it in intel.get("items", [])),
        unavailable_reason=None if intel["total_items"] > 0 else "No active intelligence items recorded.",
    )


def tool_get_flood_progression(
    db: Session, incident_id: Optional[str] = None, **_kwargs: Any
) -> Dict[str, Any]:
    if not incident_id:
        return _tool_envelope("get_flood_progression", "unavailable", "Incident ID required.", "FloodResult", {}, unavailable_reason="Select an incident.")
    prog = flood_analysis_service.get_flood_progression(db, incident_id)
    if not prog:
        return _tool_envelope("get_flood_progression", "unavailable", "Incident not found.", "FloodResult", {}, unavailable_reason="Incident not found.")
    steps = prog.get("progression", [])
    latest_ts = steps[-1].get("processing_timestamp") if steps else None
    delta_km2 = None
    if len(steps) >= 2 and steps[-1].get("total_area_km2") is not None and steps[-2].get("total_area_km2") is not None:
        delta_km2 = round(float(steps[-1]["total_area_km2"]) - float(steps[-2]["total_area_km2"]), 4)
    prog["net_change_km2"] = delta_km2
    return _tool_envelope(
        "get_flood_progression",
        "ok" if steps else "unavailable",
        f"{len(steps)} flood observation step(s) recorded." + (f" Latest net change: {delta_km2:+} km2." if delta_km2 is not None else ""),
        "PostGIS FloodResult History",
        prog,
        freshness_timestamp=latest_ts,
        is_demo=bool(prog.get("is_demo")),
        unavailable_reason=None if steps else "No satellite/SAR flood extent analyses executed yet.",
    )


def tool_get_impact_assessment(
    db: Session, incident_id: Optional[str] = None, **_kwargs: Any
) -> Dict[str, Any]:
    if not incident_id:
        return _tool_envelope("get_impact_assessment", "unavailable", "Incident ID required.", "flood_analysis_service", {}, unavailable_reason="Select an incident.")
    summary = flood_analysis_service.get_detailed_impact_summary(db, incident_id)
    if not summary:
        return _tool_envelope("get_impact_assessment", "unavailable", "Incident not found.", "flood_analysis_service", {}, unavailable_reason="Incident not found.")
    fl = summary.get("flood_analysis", {})
    area = fl.get("total_area_km2")
    return _tool_envelope(
        "get_impact_assessment",
        "ok",
        f"Mapped flood extent: {f'{area} km2' if area is not None else 'Not analyzed'}.",
        fl.get("source_data") or "PostGIS Exposure Intersections",
        summary,
        freshness_timestamp=fl.get("processing_timestamp"),
        is_demo=bool(summary.get("is_demo")),
    )


def tool_get_population_exposure(
    db: Session, incident_id: Optional[str] = None, **_kwargs: Any
) -> Dict[str, Any]:
    if not incident_id:
        return _tool_envelope("get_population_exposure", "unavailable", "Incident ID required.", "PopulationExposure", {}, unavailable_reason="Select an incident.")
    summary = flood_analysis_service.get_detailed_impact_summary(db, incident_id)
    if not summary:
        return _tool_envelope("get_population_exposure", "unavailable", "Incident not found.", "PopulationExposure", {}, unavailable_reason="Incident not found.")
    pop = summary.get("population", {})
    completed = pop.get("status") == "completed" and pop.get("total_exposed") is not None
    return _tool_envelope(
        "get_population_exposure",
        "ok" if completed else "unavailable",
        f"Estimated exposed population: {pop['total_exposed']:,}." if completed else "Population exposure unavailable.",
        pop.get("dataset_name") or pop.get("source_data") or "WorldPop/GPW Raster Integration",
        pop,
        is_demo=bool(pop.get("is_demo") or summary.get("is_demo")),
        unavailable_reason=None if completed else (pop.get("limitations") or "No permitted population raster configured."),
    )


def tool_get_affected_infrastructure(
    db: Session, incident_id: Optional[str] = None, params: Optional[Dict[str, Any]] = None, **_kwargs: Any
) -> Dict[str, Any]:
    if not incident_id:
        return _tool_envelope("get_affected_infrastructure", "unavailable", "Incident ID required.", "InfrastructureAsset", {}, unavailable_reason="Select an incident.")
    assets = infrastructure_service.list_impact_assets(
        db,
        incident_id,
        asset_type=(params or {}).get("asset_type"),
        exposure_status=(params or {}).get("exposure_status"),
        limit=250,
    )
    roads = db.execute(select(RoadSegment).where(RoadSegment.incident_id == incident_id)).scalars().all()
    blocked_roads = [
        {"id": r.id, "name": r.name or r.id, "status": r.operational_status, "flood_exposed": r.flood_exposed, "is_bridge": r.is_bridge}
        for r in roads
        if r.operational_status in ("blocked", "destroyed") or r.flood_exposed
    ]
    exposed_assets = [a for a in assets if a.get("exposure_status") == "potentially_exposed" or a.get("operational_status") in ("blocked", "destroyed")]
    inc = db.get(DisasterIncident, incident_id)
    return _tool_envelope(
        "get_affected_infrastructure",
        "ok" if (assets or roads) else "unavailable",
        f"{len(exposed_assets)} affected infrastructure asset(s), {len(blocked_roads)} blocked/exposed road segments.",
        "OpenStreetMap / PostGIS Infrastructure",
        {"assets_total": len(assets), "affected_assets": exposed_assets[:40], "affected_roads": blocked_roads[:40]},
        is_demo=bool(inc and inc.is_demo),
        unavailable_reason=None if (assets or roads) else "No OSM infrastructure ingested for this incident yet.",
    )


def tool_get_isolated_settlements(
    db: Session, incident_id: Optional[str] = None, **_kwargs: Any
) -> Dict[str, Any]:
    if not incident_id:
        return _tool_envelope("get_isolated_settlements", "unavailable", "Incident ID required.", "Settlement", {}, unavailable_reason="Select an incident.")
    rows = db.execute(select(Settlement).where(Settlement.incident_id == incident_id)).scalars().all()
    isolated = [
        {
            "id": s.id,
            "name": s.name,
            "settlement_type": s.settlement_type,
            "exposure_status": s.exposure_status,
            "priority_score": s.priority_score,
            "coordinates": geom_to_centroid_lonlat(s.geom),
        }
        for s in rows
        if s.isolation_status == "isolated"
    ]
    exposed = [s.name for s in rows if s.exposure_status == "potentially_exposed"]
    not_analyzed = sum(1 for s in rows if s.isolation_status == "not_analyzed")
    inc = db.get(DisasterIncident, incident_id)
    return _tool_envelope(
        "get_isolated_settlements",
        "ok" if rows and not_analyzed < len(rows) else "unavailable",
        f"{len(isolated)} isolated settlement(s) out of {len(rows)} tracked.",
        "NetworkX Road Connectivity Graph",
        {
            "total_settlements": len(rows),
            "isolated_count": len(isolated),
            "not_analyzed_count": not_analyzed,
            "isolated_settlements": isolated,
            "exposed_settlement_names": exposed,
        },
        is_demo=bool(inc and inc.is_demo),
        unavailable_reason=(
            "Settlement connectivity has not been computed yet."
            if (rows and not_analyzed == len(rows)) or not rows
            else None
        ),
    )


def tool_get_settlement_priority(
    db: Session, incident_id: Optional[str] = None, **_kwargs: Any
) -> Dict[str, Any]:
    if not incident_id:
        return _tool_envelope("get_settlement_priority", "unavailable", "Incident ID required.", "PriorityAssessment", {}, unavailable_reason="Select an incident.")
    pris = priority_service.list_priority_assessments(db, incident_id)
    if not pris:
        # Compute deterministically if settlements exist
        stls = db.execute(select(Settlement).where(Settlement.incident_id == incident_id)).scalars().all()
        if stls:
            pris = priority_service.compute_priority_scores(db, incident_id)
    inc = db.get(DisasterIncident, incident_id)
    return _tool_envelope(
        "get_settlement_priority",
        "ok" if pris else "unavailable",
        f"{len(pris)} settlement priority rank(s) computed." if pris else "No settlement priority data.",
        "RESQ-X Deterministic Priority Engine",
        {"priorities": pris},
        freshness_timestamp=pris[0].get("computed_at") if pris and isinstance(pris[0], dict) else None,
        is_demo=bool(inc and inc.is_demo),
        unavailable_reason=None if pris else "No settlements mapped for priority ranking.",
    )


def tool_get_rescue_routes(
    db: Session, incident_id: Optional[str] = None, params: Optional[Dict[str, Any]] = None, **_kwargs: Any
) -> Dict[str, Any]:
    if not incident_id:
        return _tool_envelope("get_rescue_routes", "unavailable", "Incident ID required.", "RescueRoute", {}, unavailable_reason="Select an incident.")
    routes = route_service.list_routes(db, incident_id)
    settlement_id = (params or {}).get("settlement_id")
    if settlement_id and not any(r.get("destination_name") for r in routes if settlement_id in str(r)):
        stls = db.execute(select(Settlement).where(Settlement.incident_id == incident_id)).scalars().all()
        target = next((s for s in stls if s.id == settlement_id), None)
        origin = next((s for s in stls if s.id != settlement_id and s.isolation_status == "connected"), None)
        if target and origin:
            try:
                computed = route_service.compute_and_save_route(db, incident_id, origin.id, target.id)
                routes = route_service.list_routes(db, incident_id)
                _ = computed
            except Exception:
                pass

    primary_ok = [r for r in routes if r["route_kind"] == "primary" and r["status"] == "feasible"]
    alt_ok = [r for r in routes if r["route_kind"] == "alternate" and r["status"] == "feasible"]
    blocked = [r for r in routes if r["status"] != "feasible"]
    inc = db.get(DisasterIncident, incident_id)
    return _tool_envelope(
        "get_rescue_routes",
        "ok" if routes else "unavailable",
        f"{len(primary_ok)} feasible primary, {len(alt_ok)} alternate, {len(blocked)} blocked/no-route corridors.",
        "NetworkX Flood-Aware Routing Engine",
        {
            "total_routes": len(routes),
            "feasible_primary": primary_ok,
            "feasible_alternate": alt_ok,
            "no_route_available": blocked,
            "routes": routes,
        },
        is_demo=bool(inc and inc.is_demo),
        unavailable_reason=None if routes else "No rescue routes computed yet for this incident.",
    )


def tool_get_available_resources(
    db: Session, incident_id: Optional[str] = None, **_kwargs: Any
) -> Dict[str, Any]:
    if not incident_id:
        return _tool_envelope("get_available_resources", "unavailable", "Incident ID required.", "ResourceInventory", {}, unavailable_reason="Select an incident.")
    resources = resource_service.list_resources(db, incident_id)
    teams = mission_service.list_teams(db, incident_id)
    shortages = [r for r in resources if r["remaining_quantity"] == 0]
    inc = db.get(DisasterIncident, incident_id)
    return _tool_envelope(
        "get_available_resources",
        "ok" if (resources or teams) else "unavailable",
        f"{len(resources)} resource stock record(s) ({len(shortages)} exhausted), {len(teams)} rescue team(s).",
        "RESQ-X Resource & Team Inventory",
        {"resources": resources, "teams": teams, "shortages": shortages},
        is_demo=bool(inc and inc.is_demo),
        unavailable_reason=None if (resources or teams) else "No resources or teams registered for this incident.",
    )


def tool_get_resource_recommendations(
    db: Session, incident_id: Optional[str] = None, **_kwargs: Any
) -> Dict[str, Any]:
    if not incident_id:
        return _tool_envelope("get_resource_recommendations", "unavailable", "Incident ID required.", "resource_service", {}, unavailable_reason="Select an incident.")
    recs = resource_service.recommend_allocations(db, incident_id)
    rec_list = recs.get("recommendations", [])
    inc = db.get(DisasterIncident, incident_id)
    return _tool_envelope(
        "get_resource_recommendations",
        "ok" if rec_list else "unavailable",
        f"{len(rec_list)} priority resource recommendation(s) computed (human review required).",
        "RESQ-X Explainable Allocation Engine",
        recs,
        is_demo=bool(inc and inc.is_demo),
        unavailable_reason=None if rec_list else "No prioritized settlements available for allocation recommendations.",
    )


def tool_get_mission_status(
    db: Session, incident_id: Optional[str] = None, **_kwargs: Any
) -> Dict[str, Any]:
    if not incident_id:
        return _tool_envelope("get_mission_status", "unavailable", "Incident ID required.", "RescueMission", {}, unavailable_reason="Select an incident.")
    missions = mission_service.list_missions(db, incident_id)
    teams = mission_service.list_teams(db, incident_id)
    disrupted = [m for m in missions if m.get("route_status") in ("rerouted", "no_route_available")]
    inc = db.get(DisasterIncident, incident_id)
    return _tool_envelope(
        "get_mission_status",
        "ok" if (missions or teams) else "unavailable",
        f"{len(missions)} rescue mission(s) ({len(disrupted)} disrupted/rerouted), {len(teams)} team(s).",
        "RESQ-X Rescue Operations",
        {"missions": missions, "teams": teams, "disrupted_missions": disrupted},
        is_demo=bool(inc and inc.is_demo),
        unavailable_reason=None if (missions or teams) else "No missions or teams registered yet.",
    )


def tool_get_field_reports(
    db: Session, incident_id: Optional[str] = None, **_kwargs: Any
) -> Dict[str, Any]:
    if not incident_id:
        return _tool_envelope("get_field_reports", "unavailable", "Incident ID required.", "FieldReport", {}, unavailable_reason="Select an incident.")
    reports = field_report_service.list_field_reports(db, incident_id)
    inc = db.get(DisasterIncident, incident_id)
    return _tool_envelope(
        "get_field_reports",
        "ok" if reports else "unavailable",
        f"{len(reports)} field report(s) recorded.",
        "RESQ-X Field Operations",
        {"reports": reports},
        freshness_timestamp=reports[0]["created_at"] if reports else None,
        is_demo=bool(inc and inc.is_demo),
        unavailable_reason=None if reports else "No field reports submitted yet.",
    )


def tool_get_satellite_observations(
    db: Session, incident_id: Optional[str] = None, **_kwargs: Any
) -> Dict[str, Any]:
    cdse = get_cdse_availability_status()
    if not incident_id:
        return _tool_envelope(
            "get_satellite_observations",
            "ok",
            "CDSE catalogue status retrieved.",
            "Copernicus Data Space Ecosystem (CDSE)",
            {"cdse_status": cdse, "scenes": [], "change_detection": {"status": "no_incident"}},
        )
    scenes = satellite_pipeline_service.list_incident_scenes(db, incident_id)
    pre_scenes = [s for s in scenes if s.role == "pre_event"]
    post_scenes = [s for s in scenes if s.role == "post_event"]
    flood_prog = flood_analysis_service.get_flood_progression(db, incident_id) or {}
    steps = flood_prog.get("progression", [])
    latest_delta = None
    if len(steps) >= 2 and steps[-1].get("total_area_km2") is not None and steps[-2].get("total_area_km2") is not None:
        latest_delta = round(float(steps[-1]["total_area_km2"]) - float(steps[-2]["total_area_km2"]), 4)

    inc = db.get(DisasterIncident, incident_id)
    return _tool_envelope(
        "get_satellite_observations",
        "ok",
        f"{len(scenes)} satellite scene metadata record(s) ({len(pre_scenes)} pre-event, {len(post_scenes)} post-event); {len(steps)} flood extent measurement(s).",
        "CDSE OData & PostGIS SatelliteScene/FloodResult",
        {
            "cdse_status": cdse,
            "scenes_count": len(scenes),
            "pre_event_scenes": len(pre_scenes),
            "post_event_scenes": len(post_scenes),
            "scenes": [
                {
                    "id": s.id,
                    "scene_id": s.scene_id,
                    "sensor": s.sensor,
                    "role": s.role,
                    "acquisition_time": s.acquisition_time.isoformat() if s.acquisition_time else None,
                    "download_status": s.download_status,
                    "polarization": s.polarization,
                    "orbit_direction": s.orbit_direction,
                    "is_demo": s.is_demo,
                }
                for s in scenes[:12]
            ],
            "change_detection": {
                "before_after_scenes_available": bool(pre_scenes and post_scenes),
                "flood_extent_observations": len(steps),
                "extent_change_km2": latest_delta,
                "note": (
                    "Product discovery metadata is separate from SAR flood segmentation; local GeoTIFF or downloaded CDSE products are required to compute new water masks."
                    if not cdse.get("download_authorized")
                    else "Authorized CDSE download & SAR preprocessing pipeline available."
                ),
            },
        },
        freshness_timestamp=(scenes[0].acquisition_time.isoformat() if scenes and scenes[0].acquisition_time else None),
        is_demo=bool(inc and inc.is_demo),
    )


def tool_get_shelter_information(
    db: Session, incident_id: Optional[str] = None, **_kwargs: Any
) -> Dict[str, Any]:
    if not incident_id:
        return _tool_envelope("get_shelter_information", "unavailable", "Incident ID required.", "InfrastructureAsset", {}, unavailable_reason="Select an incident.")
    shelters = db.execute(
        select(InfrastructureAsset).where(
            InfrastructureAsset.incident_id == incident_id,
            InfrastructureAsset.asset_type == "shelter",
        )
    ).scalars().all()
    routes = route_service.list_routes(db, incident_id)
    stls = db.execute(select(Settlement).where(Settlement.incident_id == incident_id)).scalars().all()
    open_shelters = [s for s in shelters if s.operational_status not in ("blocked", "destroyed")]
    shelter_rows = [
        {
            "id": s.id,
            "name": s.name,
            "operational_status": s.operational_status,
            "exposure_status": s.exposure_status,
            "capacity": (s.attributes or {}).get("capacity") if isinstance(s.attributes, dict) else None,
            "coordinates": geom_to_centroid_lonlat(s.geom),
        }
        for s in shelters
    ]
    vulnerable_stls = [
        s.name for s in stls if s.exposure_status == "potentially_exposed" or s.isolation_status == "isolated"
    ]
    inc = db.get(DisasterIncident, incident_id)
    return _tool_envelope(
        "get_shelter_information",
        "ok" if shelters else "unavailable",
        f"{len(open_shelters)} operational shelter(s) of {len(shelters)} mapped; {len(vulnerable_stls)} vulnerable/isolated settlement(s).",
        "OpenStreetMap / Field Operations Shelters",
        {
            "total_shelters": len(shelters),
            "open_shelters_count": len(open_shelters),
            "shelters": shelter_rows,
            "vulnerable_settlements": vulnerable_stls,
            "feasible_evacuation_corridors": [r for r in routes if r["status"] == "feasible"],
            "evacuation_advisory": (
                "Decision support only — human emergency commander authorization is required before ordering evacuations."
            ),
            "capacity_data_available": any(sr["capacity"] is not None for sr in shelter_rows),
        },
        is_demo=bool(inc and inc.is_demo),
        unavailable_reason=None if shelters else "No relief shelter records loaded for this incident.",
    )


def tool_generate_situation_report(
    db: Session,
    incident_id: Optional[str] = None,
    params: Optional[Dict[str, Any]] = None,
    actor_role: str = "operator",
    **_kwargs: Any,
) -> Dict[str, Any]:
    if not incident_id:
        return _tool_envelope("generate_situation_report", "unavailable", "Incident ID required.", "SituationReport", {}, unavailable_reason="Select an incident.")
    rpt = report_service.generate_situation_report(
        db=db,
        incident_id=incident_id,
        title=(params or {}).get("title"),
        report_kind=(params or {}).get("report_kind") or "operational",
        actor_role=actor_role,
    )
    return _tool_envelope(
        "generate_situation_report",
        "ok",
        f"Generated situation report '{rpt.title}' (status={rpt.report_status}).",
        "RESQ-X Report Synthesis Service",
        {
            "report_id": rpt.id,
            "incident_id": rpt.incident_id,
            "title": rpt.title,
            "report_status": rpt.report_status,
            "report_kind": rpt.report_kind,
            "pdf_url": f"/api/incidents/{rpt.incident_id}/reports/{rpt.id}/pdf",
            "generated_at": rpt.generated_at.isoformat(),
            "content_json": rpt.content_json,
        },
        freshness_timestamp=rpt.generated_at.isoformat(),
        is_demo=rpt.is_demo,
    )


# --- Specialized Domain Intelligence Modules (Phases 4, 5, 6, 10) ---

def analyze_predictive_risk(db: Session, incident_id: str) -> Dict[str, Any]:
    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        return {"status": "unavailable", "items": [], "limitations": ["Incident not found."]}

    flood_prog = flood_analysis_service.get_flood_progression(db, incident_id) or {}
    steps = flood_prog.get("progression", [])
    vulns = preparedness_service.list_vulnerability_assessments(db, incident_id=incident_id)
    stls = db.execute(select(Settlement).where(Settlement.incident_id == incident_id)).scalars().all()
    roads = db.execute(select(RoadSegment).where(RoadSegment.incident_id == incident_id)).scalars().all()
    alerts = watch_service.list_official_alerts(db, incident_id=incident_id, limit=5)

    flood_growing = False
    if len(steps) >= 2 and steps[-1].get("total_area_km2") is not None and steps[-2].get("total_area_km2") is not None:
        flood_growing = float(steps[-1]["total_area_km2"]) > float(steps[-2]["total_area_km2"])

    high_vuln_count = sum(1 for v in vulns if v.get("susceptibility_level") == "high")
    blocked_cnt = sum(1 for r in roads if r.operational_status in ("blocked", "destroyed"))

    settlement_risks = []
    for s in stls:
        factors = []
        score = 15.0
        if s.exposure_status == "potentially_exposed":
            score += 30.0
            factors.append("inside mapped flood polygon")
        if s.isolation_status == "isolated":
            score += 30.0
            factors.append("cut off from road/hospital network")
        if flood_growing:
            score += 12.0
            factors.append("expanding flood extent across observations")
        if high_vuln_count > 0:
            score += 8.0
            factors.append("low-lying/high terrain susceptibility zone nearby")
        if alerts:
            score += 5.0
            factors.append(f"{len(alerts)} active official bulletin(s)")
        cls = "critical" if score >= 75 else "high" if score >= 50 else "moderate" if score >= 30 else "low"
        settlement_risks.append({
            "settlement_id": s.id,
            "settlement_name": s.name,
            "risk_classification": cls,
            "risk_score": round(min(100.0, score), 1),
            "contributing_factors": factors or ["baseline monitoring"],
            "confidence": "medium" if steps else "low",
        })
    settlement_risks.sort(key=lambda x: x["risk_score"], reverse=True)

    limitations = [
        "Rule-based geospatial indicator only — not a hydrological forecast model.",
        "Live IMD rainfall gauge and CWC river-level telemetry are not connected unless configured in .env.",
    ]
    if not vulns:
        limitations.append("DEM terrain susceptibility zones not computed (DEM_RASTER_PATH unset).")

    return {
        "status": "ok" if settlement_risks else "insufficient_data",
        "is_demo": inc.is_demo,
        "flood_observations": len(steps),
        "flood_expanding": flood_growing,
        "blocked_road_segments": blocked_cnt,
        "settlement_risks": settlement_risks[:10],
        "limitations": limitations,
    }


def build_rescue_plan(db: Session, incident_id: str, settlement_id: Optional[str] = None) -> Dict[str, Any]:
    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        return {"status": "unavailable", "plans": []}

    pris = priority_service.list_priority_assessments(db, incident_id)
    if not pris:
        stls = db.execute(select(Settlement).where(Settlement.incident_id == incident_id)).scalars().all()
        if stls:
            pris = priority_service.compute_priority_scores(db, incident_id)

    routes = route_service.list_routes(db, incident_id)
    recs = resource_service.recommend_allocations(db, incident_id)
    rec_by_stl = {r["settlement_id"]: r for r in recs.get("recommendations", [])}
    missions = mission_service.list_missions(db, incident_id)
    teams = mission_service.list_teams(db, incident_id)
    avail_teams = [t for t in teams if t["status"] in ("available", "en_route")]

    targets = [p for p in pris if (not settlement_id or p["settlement_id"] == settlement_id)][:5]
    plans = []
    for p in targets:
        sid = p["settlement_id"]
        sname = p["settlement_name"]
        rec = rec_by_stl.get(sid, {})
        stl_routes = [r for r in routes if sname.lower() in (r.get("destination_name") or "").lower()]
        primary = next((r for r in stl_routes if r["route_kind"] == "primary"), None)
        alt = next((r for r in stl_routes if r["route_kind"] == "alternate"), None)
        best_route = next((r for r in (primary, alt) if r and r["status"] == "feasible"), None)

        constraints = []
        if not best_route:
            constraints.append("No verified passable road corridor — boat or airlift support required.")
        elif best_route.get("flood_exposed_segments"):
            constraints.append("Route traverses flood-exposed passable segments; verify clearance before heavy vehicle dispatch.")
        if not avail_teams:
            constraints.append("All registered rescue teams currently deployed or unavailable.")
        if recs.get("shortages"):
            constraints.append("Resource stock shortages detected in incident inventory.")

        existing_missions = [m["title"] for m in missions if m.get("target_settlement_id") == sid]
        plans.append({
            "settlement_id": sid,
            "target_settlement": sname,
            "priority_rank": p["rank"],
            "priority_score": p["total_score"],
            "reason_for_prioritization": f"Factor breakdown: {p.get('factor_breakdown', {})}",
            "suggested_resources": rec.get("suggested_resources", []),
            "suggested_team": avail_teams[0] if avail_teams else None,
            "available_route": best_route["route_kind"] if best_route else "no_route_available",
            "route_distance_km": best_route["distance_km"] if best_route else None,
            "estimated_travel_time_min": best_route["estimated_time_min"] if best_route else None,
            "operational_constraints": constraints,
            "existing_missions": existing_missions,
            "sources": ["PriorityAssessment", "RescueRoute", "ResourceInventory", "RescueTeam"],
        })

    return {"status": "ok" if plans else "unavailable", "plans": plans, "is_demo": inc.is_demo}


def parse_and_validate_field_report(
    db: Session,
    incident_id: str,
    raw_text: str,
    reporter_name: Optional[str] = None,
    lat: Optional[float] = None,
    lon: Optional[float] = None,
    attachments: Optional[List[Dict[str, Any]]] = None,
    submit: bool = False,
    actor_role: str = "field_team",
) -> Dict[str, Any]:
    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        raise ValueError("Incident not found.")

    tl = raw_text.lower()
    if "bridge" in tl and any(w in tl for w in ("block", "collaps", "destroy", "wash", "submerg")):
        report_type = "bridge_blocked"
        target_type = "bridge"
        op_status = "destroyed" if any(w in tl for w in ("collaps", "destroy", "wash")) else "blocked"
    elif "road" in tl and any(w in tl for w in ("block", "cut", "submerg", "inaccess", "flood")):
        report_type = "road_blocked"
        target_type = "road"
        op_status = "blocked"
    elif any(w in tl for w in ("maroon", "strand", "trapped", "rescue", "evacuat")):
        report_type = "rescue_needed"
        target_type = None
        op_status = None
    elif any(w in tl for w in ("depth", "water level", "feet", "meter", "metre")):
        report_type = "flood_observation"
        target_type = None
        op_status = None
    elif any(w in tl for w in ("boat", "ration", "water", "medical", "kit", "need")):
        report_type = "resource_request"
        target_type = None
        op_status = None
    else:
        report_type = "building_damage" if "damage" in tl else "general_observation"
        target_type = "building" if "damage" in tl else None
        op_status = None

    coord_match = re.search(r"(-?\d{1,2}\.\d{3,})\s*,\s*(-?\d{1,3}\.\d{3,})", raw_text)
    if lat is None and lon is None and coord_match:
        c1, c2 = float(coord_match.group(1)), float(coord_match.group(2))
        if -90 <= c1 <= 90 and -180 <= c2 <= 180:
            lat, lon = c1, c2

    missing_fields: List[str] = []
    if lat is None or lon is None:
        missing_fields.append("GPS coordinates (lat/lon)")
    if not reporter_name:
        missing_fields.append("reporter_name")

    # Duplicate & conflict checks against existing DB records
    existing = field_report_service.list_field_reports(db, incident_id)
    sig = re.sub(r"\W+", " ", tl).strip()
    duplicates = [
        r["id"] for r in existing[:20] if sig and sig in re.sub(r"\W+", " ", (r.get("summary") or "").lower())
    ]

    conflicts: List[str] = []
    if target_type == "bridge" and op_status in ("blocked", "destroyed"):
        open_bridges = db.execute(
            select(InfrastructureAsset).where(
                InfrastructureAsset.incident_id == incident_id,
                InfrastructureAsset.asset_type == "bridge",
                InfrastructureAsset.operational_status == "open",
            )
        ).scalars().all()
        for br in open_bridges:
            if br.name and br.name.lower() in tl:
                conflicts.append(
                    f"Conflicts with existing status of bridge '{br.name}' currently marked 'open'."
                )

    result: Dict[str, Any] = {
        "structured_report": {
            "incident_id": incident_id,
            "reporter_name": reporter_name or "Field Reporter (Unspecified)",
            "report_type": report_type,
            "target_feature_type": target_type,
            "operational_status": op_status,
            "lat": lat,
            "lon": lon,
            "summary": raw_text.strip(),
            "attachments": attachments or [],
            "verification_status": "unverified",
        },
        "missing_fields": missing_fields,
        "potential_duplicates": duplicates,
        "conflicts_detected": conflicts,
        "submitted": False,
    }

    if submit:
        submitted = field_report_service.submit_field_report_and_reroute(
            db=db,
            incident_id=incident_id,
            reporter_name=reporter_name or "Copilot Field Intake",
            report_type=report_type,
            summary=raw_text.strip(),
            target_feature_type=target_type,
            operational_status=op_status,
            lat=lat,
            lon=lon,
            attachments=attachments,
            actor_role=actor_role,
        )
        result["submitted"] = True
        result["submission_result"] = submitted
    return result


def get_monitoring_digest(db: Session, incident_id: Optional[str] = None) -> Dict[str, Any]:
    alerts_out: List[Dict[str, Any]] = []
    seen_keys: set[str] = set()

    def _push(key: str, what: str, location: str, why: str, source: str, ts: Optional[str], action: str, severity: str) -> None:
        h = hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]
        if h in seen_keys:
            return
        seen_keys.add(h)
        alerts_out.append({
            "id": f"mon_{h}",
            "what_changed": what,
            "location": location,
            "why_it_matters": why,
            "source": source,
            "timestamp": ts or _now_iso(),
            "recommended_next_action": action,
            "severity": severity,
        })

    # 1. Official alerts
    for a in watch_service.list_official_alerts(db, incident_id=incident_id, limit=6):
        _push(
            f"alert:{a['id']}",
            f"Official bulletin: {a['headline']}",
            a.get("region_text") or "India",
            "Authoritative hazard notification from monitoring feed.",
            a["issuer"],
            a.get("issued_at") or a.get("retrieved_at"),
            "Cross-check impacted settlements and review shelter readiness.",
            (a.get("severity") or "high").lower(),
        )

    if incident_id:
        inc = db.get(DisasterIncident, incident_id)
        if inc:
            loc_label = ", ".join(p for p in (inc.district, inc.state) if p) or inc.name
            # 2. Disrupted missions & isolated settlements
            missions = mission_service.list_missions(db, incident_id)
            for m in missions:
                if m.get("route_status") in ("rerouted", "no_route_available"):
                    _push(
                        f"msn:{m['id']}:{m['route_status']}",
                        f"Mission route {m['route_status'].replace('_', ' ')}: {m['title']}",
                        loc_label,
                        "Active rescue dispatch path affected by blocked roads/bridges.",
                        "RESQ-X Routing & Field Reports",
                        m.get("updated_at"),
                        "Review alternate corridor or switch to watercraft/air support.",
                        "critical" if m["route_status"] == "no_route_available" else "high",
                    )
            stls = db.execute(select(Settlement).where(Settlement.incident_id == incident_id)).scalars().all()
            iso_cnt = sum(1 for s in stls if s.isolation_status == "isolated")
            if iso_cnt > 0:
                _push(
                    f"iso:{incident_id}:{iso_cnt}",
                    f"{iso_cnt} settlement(s) currently isolated",
                    loc_label,
                    "Communities cut off from hospital/shelter road network.",
                    "NetworkX Connectivity Engine",
                    None,
                    "Prioritize boat/air rescue plan for top-ranked isolated settlements.",
                    "critical",
                )
            for res in resource_service.list_resources(db, incident_id):
                if res["remaining_quantity"] <= 0:
                    _push(
                        f"res:{res['id']}",
                        f"Resource exhausted: {res['resource_type']}",
                        res["location_name"],
                        "Zero unallocated units remaining in staging inventory.",
                        "ResourceInventory",
                        None,
                        "Replenish stock or reallocate from neighboring depot.",
                        "high",
                    )
            # Recent severity changes in AuditLog
            auds = db.execute(
                select(AuditLog)
                .where(AuditLog.incident_id == incident_id)
                .order_by(desc(AuditLog.created_at))
                .limit(5)
            ).scalars().all()
            for a in auds:
                if a.action == "incident_updated" and isinstance(a.details, dict) and a.details.get("new_severity") != a.details.get("old_severity"):
                    _push(
                        f"sev:{a.id}",
                        f"Incident severity updated to {a.details.get('new_severity')}",
                        loc_label,
                        "Operational escalation requires updated resource and alert review.",
                        "Incident AuditLog",
                        a.created_at.isoformat(),
                        "Re-run rescue priority assessment and verify standby teams.",
                        "high",
                    )

    return {
        "generated_at": _now_iso(),
        "total_events": len(alerts_out),
        "events": alerts_out,
        "provider_statuses": watch_service.list_provider_statuses(db),
    }


TOOL_REGISTRY: Dict[str, Dict[str, Any]] = {
    "get_incident_details": {"fn": tool_get_incident_details, "description": "Retrieve verified incident metadata and data availability."},
    "get_active_disaster_alerts": {"fn": tool_get_active_disaster_alerts, "description": "Retrieve ingested official NDMA/IMD/CWC/GDACS/USGS alerts."},
    "get_national_intelligence": {"fn": tool_get_national_intelligence, "description": "Compute deterministic multi-signal national disaster intelligence."},
    "get_flood_progression": {"fn": tool_get_flood_progression, "description": "Retrieve historical flood extent observations and net area changes."},
    "get_impact_assessment": {"fn": tool_get_impact_assessment, "description": "Retrieve mapped flood extent, exposure summary, and asset counts."},
    "get_population_exposure": {"fn": tool_get_population_exposure, "description": "Retrieve gridded raster population exposure or explicit unavailable status."},
    "get_affected_infrastructure": {"fn": tool_get_affected_infrastructure, "description": "Retrieve flood-exposed and blocked infrastructure, roads, and bridges."},
    "get_isolated_settlements": {"fn": tool_get_isolated_settlements, "description": "Retrieve settlements disconnected from hospital/shelter road networks."},
    "get_settlement_priority": {"fn": tool_get_settlement_priority, "description": "Retrieve deterministic explainable settlement rescue priority rankings."},
    "get_rescue_routes": {"fn": tool_get_rescue_routes, "description": "Retrieve primary, alternate, and blocked/no-route rescue corridors."},
    "get_available_resources": {"fn": tool_get_available_resources, "description": "Retrieve rescue resources, remaining quantities, shortages, and teams."},
    "get_resource_recommendations": {"fn": tool_get_resource_recommendations, "description": "Retrieve explainable settlement resource allocation recommendations."},
    "get_mission_status": {"fn": tool_get_mission_status, "description": "Retrieve rescue mission statuses, assigned teams, and route disruptions."},
    "get_field_reports": {"fn": tool_get_field_reports, "description": "Retrieve recent field team damage and rescue confirmation reports."},
    "get_satellite_observations": {"fn": tool_get_satellite_observations, "description": "Retrieve CDSE Sentinel-1 catalogue scenes, before/after pairing, and change status."},
    "get_shelter_information": {"fn": tool_get_shelter_information, "description": "Retrieve relief shelter locations, operational status, and evacuation feasibility."},
    "generate_situation_report": {"fn": tool_generate_situation_report, "description": "Generate a persistent database-grounded situation report with PDF link."},
}


def list_tools() -> List[Dict[str, str]]:
    return [
        {"name": name, "description": meta["description"]}
        for name, meta in TOOL_REGISTRY.items()
    ]


def execute_tool(
    db: Session,
    tool_name: str,
    incident_id: Optional[str] = None,
    params: Optional[Dict[str, Any]] = None,
    actor_role: str = "operator",
) -> Dict[str, Any]:
    if tool_name not in TOOL_REGISTRY:
        raise ValueError(f"Unknown Copilot tool: {tool_name}")
    fn: Callable[..., Dict[str, Any]] = TOOL_REGISTRY[tool_name]["fn"]
    return fn(db=db, incident_id=incident_id, params=params or {}, actor_role=actor_role)
