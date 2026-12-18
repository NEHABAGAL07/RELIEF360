from typing import Any, Dict, Optional
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.geospatial import RoadSegment, Settlement
from app.models.incident import DisasterIncident
from app.services import (
    flood_analysis_service,
    incident_service,
    infrastructure_service,
    priority_service,
    watch_service,
)
from app.services.copilot_tools_impl.common import tool_envelope
from app.services.geometry_utils import geom_to_centroid_lonlat


def tool_get_incident_details(
    db: Session, incident_id: Optional[str] = None, **_kwargs: Any
) -> Dict[str, Any]:
    if not incident_id:
        return tool_envelope(
            "get_incident_details",
            "unavailable",
            "No incident selected.",
            "DisasterIncident",
            {},
            unavailable_reason="Specify or select an active incident.",
        )
    inc = incident_service.get_incident(db, incident_id)
    if not inc:
        return tool_envelope(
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
    return tool_envelope(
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
    return tool_envelope(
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
    return tool_envelope(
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
        return tool_envelope("get_flood_progression", "unavailable", "Incident ID required.", "FloodResult", {}, unavailable_reason="Select an incident.")
    prog = flood_analysis_service.get_flood_progression(db, incident_id)
    if not prog:
        return tool_envelope("get_flood_progression", "unavailable", "Incident not found.", "FloodResult", {}, unavailable_reason="Incident not found.")
    steps = prog.get("progression", [])
    latest_ts = steps[-1].get("processing_timestamp") if steps else None
    delta_km2 = None
    if len(steps) >= 2 and steps[-1].get("total_area_km2") is not None and steps[-2].get("total_area_km2") is not None:
        delta_km2 = round(float(steps[-1]["total_area_km2"]) - float(steps[-2]["total_area_km2"]), 4)
    prog["net_change_km2"] = delta_km2
    return tool_envelope(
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
        return tool_envelope("get_impact_assessment", "unavailable", "Incident ID required.", "flood_analysis_service", {}, unavailable_reason="Select an incident.")
    summary = flood_analysis_service.get_detailed_impact_summary(db, incident_id)
    if not summary:
        return tool_envelope("get_impact_assessment", "unavailable", "Incident not found.", "flood_analysis_service", {}, unavailable_reason="Incident not found.")
    fl = summary.get("flood_analysis", {})
    area = fl.get("total_area_km2")
    return tool_envelope(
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
        return tool_envelope("get_population_exposure", "unavailable", "Incident ID required.", "PopulationExposure", {}, unavailable_reason="Select an incident.")
    summary = flood_analysis_service.get_detailed_impact_summary(db, incident_id)
    if not summary:
        return tool_envelope("get_population_exposure", "unavailable", "Incident not found.", "PopulationExposure", {}, unavailable_reason="Incident not found.")
    pop = summary.get("population", {})
    completed = pop.get("status") == "completed" and pop.get("total_exposed") is not None
    return tool_envelope(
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
        return tool_envelope("get_affected_infrastructure", "unavailable", "Incident ID required.", "InfrastructureAsset", {}, unavailable_reason="Select an incident.")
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
    return tool_envelope(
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
        return tool_envelope("get_isolated_settlements", "unavailable", "Incident ID required.", "Settlement", {}, unavailable_reason="Select an incident.")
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
    return tool_envelope(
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
        return tool_envelope("get_settlement_priority", "unavailable", "Incident ID required.", "PriorityAssessment", {}, unavailable_reason="Select an incident.")
    pris = priority_service.list_priority_assessments(db, incident_id)
    if not pris:
        stls = db.execute(select(Settlement).where(Settlement.incident_id == incident_id)).scalars().all()
        if stls:
            pris = priority_service.compute_priority_scores(db, incident_id)
    inc = db.get(DisasterIncident, incident_id)
    return tool_envelope(
        "get_settlement_priority",
        "ok" if pris else "unavailable",
        f"{len(pris)} settlement priority rank(s) computed." if pris else "No settlement priority data.",
        "RESQ-X Deterministic Priority Engine",
        {"priorities": pris},
        freshness_timestamp=pris[0].get("computed_at") if pris and isinstance(pris[0], dict) else None,
        is_demo=bool(inc and inc.is_demo),
        unavailable_reason=None if pris else "No settlements mapped for priority ranking.",
    )
