from typing import Any, Dict, List, Optional
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.geospatial import Settlement
from app.models.incident import DisasterIncident
from app.models.operations import CopilotConversation
from app.services.geometry_utils import geom_to_centroid_lonlat


def resolve_target_incident(
    db: Session,
    question: str,
    incident_id: Optional[str],
    conv: Optional[CopilotConversation],
) -> tuple[Optional[DisasterIncident], Optional[str]]:
    """Resolve target incident from explicit ID, text mention, conversation memory, or latest active record."""
    if incident_id:
        inc = db.get(DisasterIncident, incident_id)
        if not inc:
            return None, f"Incident '{incident_id}' was not found."
        return inc, None

    ql = question.lower()
    all_incs = db.execute(select(DisasterIncident).order_by(desc(DisasterIncident.updated_at))).scalars().all()
    for candidate in all_incs:
        tokens = [candidate.state, candidate.district, candidate.name]
        for tok in tokens:
            if tok and len(tok) >= 4 and tok.lower() in ql:
                return candidate, None

    if conv and conv.incident_id:
        inc = db.get(DisasterIncident, conv.incident_id)
        if inc:
            return inc, None

    return (all_incs[0] if all_incs else None), None


def select_tools_for_query(
    question: str,
    has_incident: bool,
    follow_up_settlement_id: Optional[str],
) -> Dict[str, Any]:
    ql = question.lower()
    selected: List[str] = []

    if has_incident:
        selected.append("get_incident_details")

    broad = any(k in ql for k in ("summary", "summarize", "overview", "status", "briefing"))
    wants_sitrep = any(
        k in ql
        for k in ("situation report", "generate report", "generate sitrep", "create report", "sitrep for", "complete flood situation report")
    )
    wants_isolation = any(k in ql for k in ("isolat", "cut off", "cutoff", "maroon", "settlement", "village", "which one"))
    wants_priority = any(k in ql for k in ("priorit", "critical", "most urgent", "rank", "which one"))
    wants_routes = any(k in ql for k in ("route", "alternate", "path", "corridor", "access", "highlight", "map", "focus"))
    wants_infra = any(k in ql for k in ("road", "bridge", "block", "inaccess", "damage", "infrastructure", "hospital"))
    wants_impact = any(k in ql for k in ("expos", "flood", "area", "population", "impact", "highest", "extent", "progression"))
    wants_resources = any(k in ql for k in ("resource", "boat", "ambulance", "medical", "water", "food", "allocat", "deploy", "available there", "assign", "team"))
    wants_missions = any(k in ql for k in ("mission", "team", "dispatch", "field", "deploy"))
    wants_satellite = any(k in ql for k in ("satellite", "sentinel", "sar", "cdse", "imagery", "before", "after"))
    wants_evac = any(k in ql for k in ("evacuat", "shelter", "relief camp"))
    wants_alerts = any(k in ql for k in ("alert", "watch", "ndma", "imd", "cwc", "gdacs", "usgs", "monitor"))
    wants_national = any(k in ql for k in ("national", "india", "countrywide", "all incidents"))
    wants_risk = any(k in ql for k in ("risk", "predict", "forecast", "worsen", "vulnerab", "suscept"))

    if wants_national or not has_incident:
        selected.extend(["get_national_intelligence", "get_active_disaster_alerts"])
    if has_incident:
        if broad or wants_isolation:
            selected.append("get_isolated_settlements")
        if broad or wants_priority or wants_resources or wants_evac:
            selected.append("get_settlement_priority")
        if broad or wants_infra:
            selected.append("get_affected_infrastructure")
        if broad or wants_impact:
            selected.extend(["get_impact_assessment", "get_flood_progression", "get_population_exposure"])
        if broad or wants_routes or wants_evac or (follow_up_settlement_id and any(w in ql for w in ("its ", "there", "alternate", "show it"))):
            selected.append("get_rescue_routes")
        if broad or wants_resources:
            selected.extend(["get_available_resources", "get_resource_recommendations"])
        if broad or wants_missions:
            selected.extend(["get_mission_status", "get_field_reports"])
        if wants_satellite:
            selected.extend(["get_satellite_observations", "get_flood_progression"])
        if wants_evac:
            selected.extend(["get_shelter_information", "get_isolated_settlements", "get_rescue_routes"])
        if broad or wants_alerts:
            selected.append("get_active_disaster_alerts")
        if wants_sitrep:
            selected.extend([
                "get_impact_assessment",
                "get_flood_progression",
                "get_population_exposure",
                "get_affected_infrastructure",
                "get_isolated_settlements",
                "get_settlement_priority",
                "get_available_resources",
                "get_active_disaster_alerts",
                "generate_situation_report",
            ])

        if len(selected) <= 1:
            selected.extend(["get_impact_assessment", "get_isolated_settlements", "get_settlement_priority"])

    unique_tools: List[str] = []
    seen = set()
    for name in selected:
        if name not in seen:
            seen.add(name)
            unique_tools.append(name)

    return {
        "tools": unique_tools,
        "run_risk": has_incident and (wants_risk or broad or wants_priority),
        "run_rescue_plan": has_incident and (wants_priority or wants_routes or wants_resources or wants_evac or "rescue plan" in ql),
        "run_monitoring": broad or wants_alerts or wants_risk or "monitor" in ql,
        "wants_sitrep": wants_sitrep,
        "wants_map": wants_routes or wants_satellite or "map" in ql or "highlight" in ql or "focus" in ql or "show " in ql,
    }


def _settlement_payload(s: Settlement, score_override: Optional[float] = None) -> Dict[str, Any]:
    return {
        "id": s.id,
        "name": s.name,
        "isolation_status": s.isolation_status,
        "exposure_status": s.exposure_status,
        "priority_score": score_override if score_override is not None else s.priority_score,
        "coordinates": geom_to_centroid_lonlat(s.geom),
    }


def resolve_active_settlement(
    db: Session,
    incident_id: str,
    question: str,
    conv: Optional[CopilotConversation],
    tool_outputs: Dict[str, Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    stls = db.execute(select(Settlement).where(Settlement.incident_id == incident_id)).scalars().all()
    if not stls:
        return None
    ql = question.lower()

    for s in stls:
        if s.name and s.name.lower() in ql:
            return _settlement_payload(s)

    if any(k in ql for k in ("most critical", "which one", "highest priority", "top settlement", "worst affected")):
        pris = (tool_outputs.get("get_settlement_priority") or {}).get("data", {}).get("priorities", [])
        if pris:
            top_id = pris[0]["settlement_id"]
            match = next((s for s in stls if s.id == top_id), None)
            if match:
                return _settlement_payload(match, score_override=pris[0].get("total_score"))
        iso = (tool_outputs.get("get_isolated_settlements") or {}).get("data", {}).get("isolated_settlements", [])
        if iso:
            match = next((s for s in stls if s.id == iso[0]["id"]), None)
            if match:
                return _settlement_payload(match)

    if conv and conv.active_settlement_id:
        match = next((s for s in stls if s.id == conv.active_settlement_id), None)
        if match:
            return _settlement_payload(match)

    pris = (tool_outputs.get("get_settlement_priority") or {}).get("data", {}).get("priorities", [])
    if pris:
        top_id = pris[0]["settlement_id"]
        match = next((s for s in stls if s.id == top_id), None)
        if match:
            return _settlement_payload(match, score_override=pris[0].get("total_score"))
    return None
