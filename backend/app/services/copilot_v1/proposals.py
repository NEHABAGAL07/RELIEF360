from typing import Any, Dict, List, Optional
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.incident import DisasterIncident
from app.models.operations import RescueTeam
from app.services import copilot_actions, resource_service
from app.services.geometry_utils import geom_to_centroid_lonlat


def build_workspace_actions(
    inc: Optional[DisasterIncident],
    active_settlement: Optional[Dict[str, Any]],
    tool_outputs: Dict[str, Dict[str, Any]],
    flags: Dict[str, Any],
) -> List[Dict[str, Any]]:
    actions: List[Dict[str, Any]] = []
    if inc:
        coords = geom_to_centroid_lonlat(inc.centroid_geom or inc.affected_area_geom)
        if flags.get("wants_map") or active_settlement:
            if active_settlement and active_settlement.get("coordinates"):
                actions.append({
                    "action_type": "highlight_settlement",
                    "workspace": "mapping",
                    "label": f"Focus Map on {active_settlement['name']}",
                    "params": {
                        "incident_id": inc.id,
                        "settlement_id": active_settlement["id"],
                        "settlement_name": active_settlement["name"],
                        "lon": active_settlement["coordinates"][0],
                        "lat": active_settlement["coordinates"][1],
                        "zoom": 13.5,
                    },
                })
            elif coords:
                actions.append({
                    "action_type": "focus_map",
                    "workspace": "mapping",
                    "label": f"Focus Map on {inc.name}",
                    "params": {"incident_id": inc.id, "lon": coords[0], "lat": coords[1], "zoom": 10.5},
                })

        if "get_impact_assessment" in tool_outputs:
            actions.append({
                "action_type": "navigate",
                "workspace": "impact",
                "label": "Open Impact Assessment",
                "params": {"incident_id": inc.id, "path": "/impact"},
            })
        if "get_rescue_routes" in tool_outputs or "get_available_resources" in tool_outputs or "get_isolated_settlements" in tool_outputs:
            actions.append({
                "action_type": "navigate",
                "workspace": "rescue",
                "label": "Open Rescue Operations",
                "params": {
                    "incident_id": inc.id,
                    "path": "/rescue",
                    "settlement_id": active_settlement["id"] if active_settlement else None,
                },
            })
        if "generate_situation_report" in tool_outputs:
            rep = tool_outputs["generate_situation_report"].get("data", {})
            if rep.get("report_id"):
                actions.append({
                    "action_type": "open_report",
                    "workspace": "reports",
                    "label": "Download Situation Report PDF",
                    "params": {
                        "incident_id": inc.id,
                        "report_id": rep["report_id"],
                        "pdf_url": rep["pdf_url"],
                        "path": "/reports",
                    },
                })
    if "get_national_intelligence" in tool_outputs:
        actions.append({
            "action_type": "navigate",
            "workspace": "command",
            "label": "Open Command Center",
            "params": {"path": "/command"},
        })
    return actions[:5]


def maybe_stage_critical_proposals(
    db: Session,
    inc: Optional[DisasterIncident],
    question: str,
    owner_key: str,
    conv_id: Optional[str],
    active_settlement: Optional[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    if not inc:
        return []
    ql = question.lower()
    proposals: List[Dict[str, Any]] = []
    target_name = active_settlement["name"] if active_settlement else inc.name
    target_id = active_settlement["id"] if active_settlement else None

    wants_assign = any(w in ql for w in ("assign", "dispatch", "send team", "deploy team")) and any(w in ql for w in ("team", "ndrf", "sdrf", "mission", "rescue"))
    wants_alloc = any(w in ql for w in ("allocate", "send", "deploy", "commit", "dispatch")) and any(
        w in ql for w in ("boat", "ambulance", "medical", "water", "food", "resource", "ration", "shelter")
    )
    wants_evac = any(w in ql for w in ("order evacuation", "evacuate", "issue evacuation", "confirm evacuation", "stage evacuation"))
    wants_alert = any(w in ql for w in ("publish alert", "broadcast alert", "send alert", "issue alert"))

    if wants_assign:
        teams = db.execute(select(RescueTeam).where(RescueTeam.incident_id == inc.id)).scalars().all()
        free_team = next((t for t in teams if t.status == "available"), None)
        warnings = []
        if not free_team:
            warnings.append("No team currently has status='available'; assign/approve only after freeing a deployed unit.")
        p = copilot_actions.create_action_proposal(
            db=db,
            incident_id=inc.id,
            owner_key=owner_key,
            conversation_id=conv_id,
            action_type="assign_team",
            title=f"Dispatch {free_team.name if free_team else 'Rescue Team'} to {target_name}",
            target_location=target_name,
            resources_involved=[free_team.name] if free_team else ["No available team in DB"],
            expected_impact=f"Creates rescue mission for {target_name} and sets team status to deployed.",
            warnings=warnings,
            payload={
                "mission_title": f"Rescue Dispatch: {target_name}",
                "target_settlement_id": target_id,
                "team_id": free_team.id if free_team else None,
                "priority_level": "critical" if (active_settlement and active_settlement.get("isolation_status") == "isolated") else "high",
                "notes": f"Proposed by Copilot 2.0 from prompt: {question[:180]}",
            },
            risk_tier="critical",
        )
        proposals.append(copilot_actions.serialize_proposal(p))

    if wants_alloc:
        res_rows = resource_service.list_resources(db, inc.id)
        matching_res = next(
            (r for r in res_rows if r["remaining_quantity"] > 0 and (r["resource_type"].lower() in ql or "resource" in ql)),
            next((r for r in res_rows if r["remaining_quantity"] > 0), None),
        )
        if matching_res:
            qty = min(2, int(matching_res["remaining_quantity"]))
            warnings = []
            if matching_res["remaining_quantity"] <= qty:
                warnings.append(f"Allocating {qty} will exhaust remaining {matching_res['resource_type']} at {matching_res['location_name']}.")
            p = copilot_actions.create_action_proposal(
                db=db,
                incident_id=inc.id,
                owner_key=owner_key,
                conversation_id=conv_id,
                action_type="allocate_resource",
                title=f"Allocate {qty} {matching_res['resource_type']} -> {target_name}",
                target_location=target_name,
                resources_involved=[f"{qty}x {matching_res['resource_type']} ({matching_res['location_name']})"],
                expected_impact=f"Reserves {qty} unit(s) cleanly and prevents double allocation against inventory.",
                warnings=warnings,
                payload={
                    "resource_id": matching_res["id"],
                    "quantity": qty,
                    "target_settlement_id": target_id,
                },
                risk_tier="critical",
            )
            proposals.append(copilot_actions.serialize_proposal(p))

    if wants_evac:
        p = copilot_actions.create_action_proposal(
            db=db,
            incident_id=inc.id,
            owner_key=owner_key,
            conversation_id=conv_id,
            action_type="confirm_evacuation_plan",
            title=f"Authorize Evacuation Staging: {target_name}",
            target_location=target_name,
            resources_involved=["Evacuation Mission Staging", "Relief Shelters"],
            expected_impact=f"Creates critical evacuation coordination mission for {target_name} once approved.",
            warnings=["Human emergency commander authorization required before issuing public evacuation orders."],
            payload={"title": f"Evacuation Support: {target_name}", "target_settlement_id": target_id},
            risk_tier="critical",
        )
        proposals.append(copilot_actions.serialize_proposal(p))

    if wants_alert:
        p = copilot_actions.create_action_proposal(
            db=db,
            incident_id=inc.id,
            owner_key=owner_key,
            conversation_id=conv_id,
            action_type="publish_alert",
            title=f"Publish Operational Alert for {target_name}",
            target_location=target_name,
            resources_involved=["RESQ-X Real-Time Notification Hub"],
            expected_impact="Broadcasts verified alert notification to active Command Center WebSocket subscribers.",
            warnings=["Verify location & route constraints before broadcasting operational alert."],
            payload={"title": f"Operational Advisory: {target_name}", "severity": "high", "message": question[:400]},
            risk_tier="critical",
        )
        proposals.append(copilot_actions.serialize_proposal(p))

    return proposals
