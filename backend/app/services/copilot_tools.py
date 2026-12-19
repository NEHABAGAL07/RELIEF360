"""
Thin orchestrator & backward-compatible barrel for Copilot deterministic tools & domain intelligence.
Delegates implementation to `app.services.copilot_tools_impl.*`.
"""
from typing import Any, Callable, Dict, List, Optional
from sqlalchemy.orm import Session

from app.services.copilot_tools_impl.common import (
    now_iso as _now_iso,
    tool_envelope as _tool_envelope,
)
from app.services.copilot_tools_impl.domain_intelligence import (
    analyze_predictive_risk,
    build_rescue_plan,
    get_monitoring_digest,
    parse_and_validate_field_report,
)
from app.services.copilot_tools_impl.incident_and_impact import (
    tool_get_active_disaster_alerts,
    tool_get_affected_infrastructure,
    tool_get_flood_progression,
    tool_get_impact_assessment,
    tool_get_incident_details,
    tool_get_isolated_settlements,
    tool_get_national_intelligence,
    tool_get_population_exposure,
    tool_get_settlement_priority,
)
from app.services.copilot_tools_impl.operations_and_reports import (
    tool_generate_situation_report,
    tool_get_available_resources,
    tool_get_field_reports,
    tool_get_mission_status,
    tool_get_rescue_routes,
    tool_get_resource_recommendations,
    tool_get_satellite_observations,
    tool_get_shelter_information,
)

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


__all__ = [
    "TOOL_REGISTRY",
    "_now_iso",
    "_tool_envelope",
    "analyze_predictive_risk",
    "build_rescue_plan",
    "execute_tool",
    "get_monitoring_digest",
    "list_tools",
    "parse_and_validate_field_report",
    "tool_generate_situation_report",
    "tool_get_active_disaster_alerts",
    "tool_get_affected_infrastructure",
    "tool_get_available_resources",
    "tool_get_field_reports",
    "tool_get_flood_progression",
    "tool_get_impact_assessment",
    "tool_get_incident_details",
    "tool_get_isolated_settlements",
    "tool_get_mission_status",
    "tool_get_national_intelligence",
    "tool_get_population_exposure",
    "tool_get_rescue_routes",
    "tool_get_resource_recommendations",
    "tool_get_satellite_observations",
    "tool_get_settlement_priority",
    "tool_get_shelter_information",
]
