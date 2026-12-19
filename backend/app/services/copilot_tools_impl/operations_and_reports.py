from typing import Any, Dict, Optional
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.geospatial import InfrastructureAsset, Settlement
from app.models.incident import DisasterIncident
from app.providers.satellite import get_cdse_availability_status
from app.services import (
    field_report_service,
    flood_analysis_service,
    mission_service,
    report_service,
    resource_service,
    route_service,
    satellite_pipeline_service,
)
from app.services.copilot_tools_impl.common import tool_envelope
from app.services.geometry_utils import geom_to_centroid_lonlat


def tool_get_rescue_routes(
    db: Session, incident_id: Optional[str] = None, params: Optional[Dict[str, Any]] = None, **_kwargs: Any
) -> Dict[str, Any]:
    if not incident_id:
        return tool_envelope("get_rescue_routes", "unavailable", "Incident ID required.", "RescueRoute", {}, unavailable_reason="Select an incident.")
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
    return tool_envelope(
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
        return tool_envelope("get_available_resources", "unavailable", "Incident ID required.", "ResourceInventory", {}, unavailable_reason="Select an incident.")
    resources = resource_service.list_resources(db, incident_id)
    teams = mission_service.list_teams(db, incident_id)
    shortages = [r for r in resources if r["remaining_quantity"] == 0]
    inc = db.get(DisasterIncident, incident_id)
    return tool_envelope(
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
        return tool_envelope("get_resource_recommendations", "unavailable", "Incident ID required.", "resource_service", {}, unavailable_reason="Select an incident.")
    recs = resource_service.recommend_allocations(db, incident_id)
    rec_list = recs.get("recommendations", [])
    inc = db.get(DisasterIncident, incident_id)
    return tool_envelope(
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
        return tool_envelope("get_mission_status", "unavailable", "Incident ID required.", "RescueMission", {}, unavailable_reason="Select an incident.")
    missions = mission_service.list_missions(db, incident_id)
    teams = mission_service.list_teams(db, incident_id)
    disrupted = [m for m in missions if m.get("route_status") in ("rerouted", "no_route_available")]
    inc = db.get(DisasterIncident, incident_id)
    return tool_envelope(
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
        return tool_envelope("get_field_reports", "unavailable", "Incident ID required.", "FieldReport", {}, unavailable_reason="Select an incident.")
    reports = field_report_service.list_field_reports(db, incident_id)
    inc = db.get(DisasterIncident, incident_id)
    return tool_envelope(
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
        return tool_envelope(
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
    return tool_envelope(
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
        return tool_envelope("get_shelter_information", "unavailable", "Incident ID required.", "InfrastructureAsset", {}, unavailable_reason="Select an incident.")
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
    return tool_envelope(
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
        return tool_envelope("generate_situation_report", "unavailable", "Incident ID required.", "SituationReport", {}, unavailable_reason="Select an incident.")
    rpt = report_service.generate_situation_report(
        db=db,
        incident_id=incident_id,
        title=(params or {}).get("title"),
        report_kind=(params or {}).get("report_kind") or "operational",
        actor_role=actor_role,
    )
    return tool_envelope(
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
