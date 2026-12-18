from typing import Any, Dict, List, Optional
from app.models.incident import DisasterIncident


def build_facts_and_answer(
    inc: Optional[DisasterIncident],
    tool_outputs: Dict[str, Dict[str, Any]],
    active_settlement: Optional[Dict[str, Any]],
    predictive_risk: Optional[Dict[str, Any]],
    rescue_plans: Optional[Dict[str, Any]],
    rag_chunks: List[Dict[str, Any]],
    question: str,
) -> Dict[str, Any]:
    verified_facts: List[str] = []
    estimates: List[str] = []
    unavailable: List[str] = []

    if inc:
        if inc.is_demo:
            verified_facts.append(
                f"DEMO SCENARIO ACTIVE: {inc.name} ({inc.hazard_type}, severity={inc.severity or 'Unspecified'}, is_demo=true, data_role='demo')."
            )
        else:
            verified_facts.append(
                f"Incident: {inc.name} ({inc.hazard_type}, severity={inc.severity or 'Unspecified'}, status={inc.status})."
            )

    if active_settlement:
        verified_facts.append(
            f"Active Target Settlement: {active_settlement['name']} (isolation={active_settlement['isolation_status']}, exposure={active_settlement['exposure_status']})."
        )

    if "get_national_intelligence" in tool_outputs:
        nat = tool_outputs["get_national_intelligence"].get("data", {})
        verified_facts.append(
            f"National Overview: {nat.get('active_incidents', 0)} active incident(s), {nat.get('critical_alerts', 0)} official alert(s)."
        )

    if "get_isolated_settlements" in tool_outputs:
        iso = tool_outputs["get_isolated_settlements"].get("data", {})
        cnt = iso.get("isolated_count", 0)
        tot = iso.get("total_settlements", 0)
        if cnt > 0:
            names = ", ".join(s["name"] for s in iso.get("isolated_settlements", []))
            verified_facts.append(f"Isolated settlements ({cnt} of {tot}): {names}.")
        elif iso.get("not_analyzed_count", 0) == tot and tot > 0:
            unavailable.append("Settlement connectivity/isolation has not been analyzed yet.")
        elif tot == 0:
            unavailable.append("No settlements loaded for this incident.")
        else:
            verified_facts.append(f"No isolated settlements detected among {tot} tracked settlements.")

    if "get_affected_infrastructure" in tool_outputs:
        inf = tool_outputs["get_affected_infrastructure"].get("data", {})
        if inf.get("blocked_roads"):
            verified_facts.append(
                "Blocked/destroyed roads: " + ", ".join(r.get("name") or r["id"] for r in inf["blocked_roads"][:6]) + "."
            )
        if inf.get("blocked_bridges"):
            verified_facts.append(
                "Blocked/damaged bridges: " + ", ".join(b["name"] for b in inf["blocked_bridges"][:6]) + "."
            )
        if inf.get("flood_exposed_open_roads"):
            estimates.append(
                "Flood-exposed open roads: " + ", ".join(r.get("name") or r["id"] for r in inf["flood_exposed_open_roads"][:6]) + "."
            )

    if "get_impact_assessment" in tool_outputs:
        imp = tool_outputs["get_impact_assessment"].get("data", {})
        fl = imp.get("flood_analysis") or {}
        if fl.get("total_area_km2") is not None:
            estimates.append(
                f"Mapped flood extent: {fl['total_area_km2']} km2 (source={fl.get('source_data')}, method={fl.get('processing_method') or fl.get('pipeline_version')})."
            )
        else:
            unavailable.append("Satellite flood extent analysis has not been executed for this incident.")

    if "get_population_exposure" in tool_outputs:
        pop_env = tool_outputs["get_population_exposure"]
        pop = pop_env.get("data", {})
        if pop.get("status") == "completed" and pop.get("total_exposed") is not None:
            estimates.append(
                f"Estimated exposed population: {pop['total_exposed']} ({pop.get('dataset_name')}, resolution={pop.get('spatial_resolution')})."
            )
        else:
            unavailable.append(pop_env.get("unavailable_reason") or "Population exposure raster unavailable.")

    if "get_rescue_routes" in tool_outputs:
        rt = tool_outputs["get_rescue_routes"].get("data", {})
        alt = rt.get("feasible_alternate", [])
        pri = rt.get("feasible_primary", [])
        nor = rt.get("no_route_available", [])
        if active_settlement:
            sname = active_settlement["name"].lower()
            matching_alt = [r for r in alt if sname in (r.get("destination_name") or "").lower()]
            matching_pri = [r for r in pri if sname in (r.get("destination_name") or "").lower()]
            matching_nor = [r for r in nor if sname in (r.get("destination_name") or "").lower()]
            if matching_alt:
                verified_facts.append(
                    f"Alternate route for {active_settlement['name']}: "
                    + "; ".join(f"{r['origin_name']} -> {r['destination_name']} ({r['distance_km']} km)" for r in matching_alt)
                    + "."
                )
            elif matching_pri:
                verified_facts.append(
                    f"Primary passable route for {active_settlement['name']}: "
                    + "; ".join(f"{r['origin_name']} -> {r['destination_name']} ({r['distance_km']} km)" for r in matching_pri)
                    + "."
                )
            elif matching_nor:
                verified_facts.append(
                    f"No passable road route exists to {active_settlement['name']} — boat/air rescue required."
                )
        else:
            if alt:
                verified_facts.append(
                    "Feasible alternate rescue routes: "
                    + "; ".join(f"{r['origin_name']} -> {r['destination_name']} ({r['distance_km']} km)" for r in alt[:4])
                    + "."
                )
            if nor:
                verified_facts.append(
                    "No feasible road path: " + "; ".join(f"{r['origin_name']} -> {r['destination_name']}" for r in nor[:4]) + "."
                )
        if rt.get("total_routes", 0) == 0:
            unavailable.append("No rescue routes computed yet for this incident.")

    if "get_available_resources" in tool_outputs:
        res_data = tool_outputs["get_available_resources"].get("data", {})
        inv = res_data.get("resources", [])
        teams = res_data.get("teams", [])
        if inv:
            summary_items = [
                f"{i['resource_type']} ({i['remaining_quantity']}/{i['available_quantity']} at {i['location_name']})"
                for i in inv[:5]
            ]
            verified_facts.append("Available resources: " + "; ".join(summary_items) + ".")
        else:
            unavailable.append("No resource inventory records registered for this incident.")
        if teams:
            verified_facts.append(
                "Rescue teams: "
                + "; ".join(f"{t['name']} ({t['status']})" for t in teams[:5])
                + "."
            )
        if res_data.get("shortages"):
            verified_facts.append(
                f"Resource shortages detected for {len(res_data['shortages'])} stock item(s) / settlement requirement(s)."
            )

    if "get_settlement_priority" in tool_outputs:
        pris = tool_outputs["get_settlement_priority"].get("data", {}).get("priorities", [])
        if pris:
            estimates.append(
                "Rescue priority ranking: "
                + "; ".join(f"#{p['rank']} {p['settlement_name']} (score {p['total_score']})" for p in pris[:4])
                + "."
            )
        else:
            unavailable.append("Settlement priority scoring has not been computed yet.")

    if "get_shelter_information" in tool_outputs:
        sh = tool_outputs["get_shelter_information"].get("data", {})
        if sh.get("total_shelters", 0) > 0:
            verified_facts.append(
                f"Shelters: {sh.get('open_shelters_count', 0)} operational of {sh['total_shelters']} mapped ({len(sh.get('feasible_evacuation_corridors', []))} feasible road corridors)."
            )
            if not sh.get("capacity_data_available"):
                unavailable.append("Verified shelter bed/person capacity counts unavailable in OSM attributes.")
        else:
            unavailable.append("No relief shelters mapped for this incident.")

    if "get_satellite_observations" in tool_outputs:
        sat = tool_outputs["get_satellite_observations"].get("data", {})
        cd = sat.get("change_detection", {})
        verified_facts.append(
            f"Satellite Catalogue: {sat.get('scenes_count', 0)} Sentinel-1 metadata scene(s) ({sat.get('pre_event_scenes', 0)} pre-event, {sat.get('post_event_scenes', 0)} post-event)."
        )
        if cd.get("extent_change_km2") is not None:
            estimates.append(f"Flood extent delta across observations: {cd['extent_change_km2']:+} km2.")
        if not (sat.get("cdse_status") or {}).get("download_authorized"):
            unavailable.append("CDSE imagery download credentials not configured — catalogue discovery only, no live SAR download executed.")

    if "get_active_disaster_alerts" in tool_outputs:
        al = tool_outputs["get_active_disaster_alerts"].get("data", {}).get("alerts", [])
        if al:
            verified_facts.append(
                "Official alerts: " + "; ".join(f"[{a['issuer']}] {a['headline']} ({a.get('severity')})" for a in al[:3]) + "."
            )

    if "generate_situation_report" in tool_outputs:
        rep = tool_outputs["generate_situation_report"].get("data", {})
        if rep.get("report_id"):
            verified_facts.append(
                f"Situation Report generated: '{rep['title']}' (id={rep['report_id']}, PDF: {rep['pdf_url']})."
            )

    if predictive_risk and predictive_risk.get("settlement_risks"):
        top_r = predictive_risk["settlement_risks"][:3]
        estimates.append(
            "Predictive Geospatial Risk: "
            + "; ".join(f"{r['settlement_name']}={r['risk_classification'].upper()} ({r['risk_score']}/100)" for r in top_r)
            + "."
        )
        for lim in predictive_risk.get("limitations", [])[:2]:
            if lim not in unavailable:
                unavailable.append(lim)

    if rescue_plans and rescue_plans.get("plans"):
        p0 = rescue_plans["plans"][0]
        estimates.append(
            f"Top Rescue Plan ({p0['target_settlement']}): route={p0['available_route']}"
            + (f", distance={p0['route_distance_km']} km" if p0.get("route_distance_km") is not None else "")
            + "."
        )

    lines = []
    if verified_facts:
        lines.append("Verified Operational Records:\n- " + "\n- ".join(verified_facts))
    if estimates:
        lines.append("Model / GIS Estimates:\n- " + "\n- ".join(estimates))
    if unavailable:
        lines.append("Unavailable / Limitations:\n- " + "\n- ".join(unavailable))
    if rag_chunks:
        lines.append("NDMA / SOP Guidance:\n- " + rag_chunks[0]["content"])

    return {
        "answer": "\n\n".join(lines) if lines else "No operational records matched this query yet.",
        "verified_facts": verified_facts,
        "estimates": estimates,
        "unavailable": unavailable,
    }
