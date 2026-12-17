from datetime import datetime, timezone
import json
import re
from typing import Any, Dict, List, Optional
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.geospatial import InfrastructureAsset, RoadSegment, Settlement
from app.models.incident import DisasterIncident, new_id
from app.models.operations import (
    CopilotConversation,
    CopilotMessage,
    FieldReport,
    KnowledgeChunk,
    KnowledgeDocument,
    OfficialAlert,
    RescueMission,
    RescueTeam,
)
from app.providers.llm import generate_llm_completion, get_llm_status
from app.services import (
    copilot_actions,
    copilot_tools,
    flood_analysis_service,
    priority_service,
    resource_service,
    route_service,
)
from app.services.geometry_utils import geom_to_centroid_lonlat

DEFAULT_GUIDELINES = [
    {
        "id": "kdoc_ndma_flood_2008",
        "title": "NDMA National Guidelines: Management of Floods (India)",
        "category": "flood_sop",
        "source_organization": "National Disaster Management Authority (NDMA)",
        "source_url": "https://ndma.gov.in/",
        "published_year": 2008,
        "chunks": [
            "Search and Rescue Priority: Marooned habitations, char/island settlements, hospitals, and vulnerable populations without road connectivity must be prioritized for watercraft or aerial evacuation.",
            "Bridge & Road Verification: Floodwater overtopping does not automatically confirm structural collapse; field engineering verification is required before reopening damaged bridges to heavy rescue vehicles.",
        ],
    },
    {
        "id": "kdoc_ndma_irs_2010",
        "title": "NDMA Incident Response System (IRS) Operational Standards",
        "category": "incident_command",
        "source_organization": "National Disaster Management Authority (NDMA)",
        "source_url": "https://ndma.gov.in/",
        "published_year": 2010,
        "chunks": [
            "Situation Reports (SITREP): Operational briefings must clearly separate verified field confirmations from preliminary satellite/model estimates and explicitly declare data gaps or unavailable counts.",
            "Resource Staging: NDRF/SDRF boat teams, medical kits, and relief shelters require human incident commander approval before final dispatch commitment.",
        ],
    },
]


def seed_default_knowledge_base(db: Session) -> int:
    added = 0
    for doc in DEFAULT_GUIDELINES:
        if db.get(KnowledgeDocument, doc["id"]):
            continue
        kd = KnowledgeDocument(
            id=doc["id"],
            title=doc["title"],
            category=doc["category"],
            source_organization=doc["source_organization"],
            source_url=doc["source_url"],
            published_year=doc["published_year"],
        )
        db.add(kd)
        db.flush()
        for idx, content in enumerate(doc["chunks"]):
            db.add(
                KnowledgeChunk(
                    id=f"{doc['id']}_c{idx}",
                    document_id=kd.id,
                    chunk_index=idx,
                    content=content,
                    metadata_json={"category": doc["category"], "title": doc["title"]},
                )
            )
        added += 1
    if added:
        db.commit()
    return added


def add_knowledge_document(
    db: Session,
    title: str,
    category: str,
    source_organization: str,
    content: str,
    source_url: Optional[str] = None,
) -> Dict[str, Any]:
    kd = KnowledgeDocument(
        id=new_id("kdoc"),
        title=title,
        category=category,
        source_organization=source_organization,
        source_url=source_url,
    )
    db.add(kd)
    db.flush()
    paragraphs = [p.strip() for p in re.split(r"\n{2,}", content) if p.strip()] or [content.strip()]
    for idx, para in enumerate(paragraphs):
        db.add(
            KnowledgeChunk(
                id=new_id("kchk"),
                document_id=kd.id,
                chunk_index=idx,
                content=para,
                metadata_json={"category": category, "title": title},
            )
        )
    db.commit()
    return {"id": kd.id, "title": kd.title, "chunks_created": len(paragraphs)}


def search_knowledge_chunks(db: Session, query: str, top_k: int = 3) -> List[Dict[str, Any]]:
    seed_default_knowledge_base(db)
    tokens = {t for t in re.findall(r"[a-z0-9]{3,}", query.lower())}
    chunks = db.execute(select(KnowledgeChunk, KnowledgeDocument).join(KnowledgeDocument)).all()
    scored = []
    for chk, doc in chunks:
        text_tokens = set(re.findall(r"[a-z0-9]{3,}", f"{doc.title} {chk.content}".lower()))
        overlap = len(tokens & text_tokens)
        if overlap > 0 or not tokens:
            scored.append(
                {
                    "chunk_id": chk.id,
                    "document_title": doc.title,
                    "source_organization": doc.source_organization,
                    "content": chk.content,
                    "score": overlap,
                }
            )
    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:top_k]


def _resolve_target_incident(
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


def _select_tools_for_query(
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

    # Deduplicate preserving order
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


def _resolve_active_settlement(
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

    # 1. Explicit settlement name match in query
    for s in stls:
        if s.name and s.name.lower() in ql:
            return {
                "id": s.id,
                "name": s.name,
                "isolation_status": s.isolation_status,
                "exposure_status": s.exposure_status,
                "priority_score": s.priority_score,
                "coordinates": geom_to_centroid_lonlat(s.geom),
            }

    # 2. If user asks "which one is the most critical?" or similar, bind top priority / isolated settlement
    if any(k in ql for k in ("most critical", "which one", "highest priority", "top settlement", "worst affected")):
        pris = (tool_outputs.get("get_settlement_priority") or {}).get("data", {}).get("priorities", [])
        if pris:
            top_id = pris[0]["settlement_id"]
            match = next((s for s in stls if s.id == top_id), None)
            if match:
                return {
                    "id": match.id,
                    "name": match.name,
                    "isolation_status": match.isolation_status,
                    "exposure_status": match.exposure_status,
                    "priority_score": pris[0].get("total_score"),
                    "coordinates": geom_to_centroid_lonlat(match.geom),
                }
        iso = (tool_outputs.get("get_isolated_settlements") or {}).get("data", {}).get("isolated_settlements", [])
        if iso:
            match = next((s for s in stls if s.id == iso[0]["id"]), None)
            if match:
                return {
                    "id": match.id,
                    "name": match.name,
                    "isolation_status": match.isolation_status,
                    "exposure_status": match.exposure_status,
                    "priority_score": match.priority_score,
                    "coordinates": geom_to_centroid_lonlat(match.geom),
                }

    # 3. Follow-up pronouning / conversation carry-over
    if conv and conv.active_settlement_id:
        match = next((s for s in stls if s.id == conv.active_settlement_id), None)
        if match:
            return {
                "id": match.id,
                "name": match.name,
                "isolation_status": match.isolation_status,
                "exposure_status": match.exposure_status,
                "priority_score": match.priority_score,
                "coordinates": geom_to_centroid_lonlat(match.geom),
            }

    # 4. Default to top priority if any priorities computed
    pris = (tool_outputs.get("get_settlement_priority") or {}).get("data", {}).get("priorities", [])
    if pris:
        top_id = pris[0]["settlement_id"]
        match = next((s for s in stls if s.id == top_id), None)
        if match:
            return {
                "id": match.id,
                "name": match.name,
                "isolation_status": match.isolation_status,
                "exposure_status": match.exposure_status,
                "priority_score": pris[0].get("total_score"),
                "coordinates": geom_to_centroid_lonlat(match.geom),
            }
    return None


def _build_facts_and_answer(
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


def _build_workspace_actions(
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


def _maybe_stage_critical_proposals(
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


async def ask_copilot(
    db: Session,
    question: str,
    incident_id: Optional[str] = None,
    conversation_id: Optional[str] = None,
    owner_key: str = "operator",
    actor_role: str = "operator",
    persist: bool = True,
) -> Dict[str, Any]:
    conv: Optional[CopilotConversation] = None
    history_messages: List[Dict[str, str]] = []

    if conversation_id:
        conv = db.get(CopilotConversation, conversation_id)
        if not conv:
            raise ValueError(f"Conversation '{conversation_id}' not found.")
        if conv.owner_key != owner_key:
            raise PermissionError("You do not have access to this conversation.")
        prev_msgs = db.execute(
            select(CopilotMessage)
            .where(CopilotMessage.conversation_id == conv.id)
            .order_by(desc(CopilotMessage.created_at))
            .limit(8)
        ).scalars().all()
        history_messages = [
            {"role": m.role, "content": m.content}
            for m in reversed(prev_msgs)
        ]

    inc, err_msg = _resolve_target_incident(db, question, incident_id, conv)
    if incident_id and not inc:
        return {
            "status": "no_incident",
            "mode": "grounded_deterministic",
            "incident_id": None,
            "is_demo": False,
            "answer": err_msg or "Requested incident does not exist.",
            "verified_facts": [],
            "estimates": [],
            "unavailable_information": [err_msg or "Incident ID not found."],
            "sources": [],
            "tool_calls": [],
            "workspace_actions": [],
            "proposed_actions": [],
            "llm": get_llm_status(),
            "llm_error": None,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    if persist and not conv:
        conv = copilot_actions.create_conversation(
            db,
            owner_key=owner_key,
            incident_id=inc.id if inc else None,
            title=question[:64],
        )

    flags = _select_tools_for_query(
        question,
        has_incident=bool(inc),
        follow_up_settlement_id=conv.active_settlement_id if conv else None,
    )

    tool_outputs: Dict[str, Dict[str, Any]] = {}
    tool_calls_meta: List[Dict[str, Any]] = []
    for tname in flags["tools"]:
        out = copilot_tools.execute_tool(
            db=db,
            tool_name=tname,
            incident_id=inc.id if inc else None,
            params={},
            actor_role=actor_role,
        )
        tool_outputs[tname] = out
        tool_calls_meta.append({
            "tool_name": out["tool_name"],
            "status": out["status"],
            "summary": out["summary"],
            "source": out["source"],
            "freshness_timestamp": out.get("freshness_timestamp"),
            "is_demo": bool(out.get("is_demo", False)),
            "unavailable_reason": out.get("unavailable_reason"),
        })

    active_settlement = (
        _resolve_active_settlement(db, inc.id, question, conv, tool_outputs)
        if inc
        else None
    )

    predictive_risk = (
        copilot_tools.analyze_predictive_risk(db, inc.id)
        if inc and flags["run_risk"]
        else None
    )
    rescue_plans = (
        copilot_tools.build_rescue_plan(db, inc.id, settlement_id=active_settlement["id"] if active_settlement else None)
        if inc and flags["run_rescue_plan"]
        else None
    )
    monitoring = (
        copilot_tools.get_monitoring_digest(db, inc.id if inc else None)
        if flags["run_monitoring"]
        else None
    )

    rag_chunks = search_knowledge_chunks(db, question, top_k=3)
    det = _build_facts_and_answer(
        inc=inc,
        tool_outputs=tool_outputs,
        active_settlement=active_settlement,
        predictive_risk=predictive_risk,
        rescue_plans=rescue_plans,
        rag_chunks=rag_chunks,
        question=question,
    )

    llm_status = get_llm_status()
    mode = "grounded_deterministic"
    final_answer = det["answer"]
    llm_error = None

    if llm_status["configured"]:
        sys_prompt = (
            "You are RELIEF360 Copilot 2.0, an India-first disaster intelligence & rescue response AI agent. "
            "Use ONLY verified data in TOOL_OUTPUTS, ACTIVE_SETTLEMENT, PREDICTIVE_RISK, RESCUE_PLANS, and GUIDANCE_CHUNKS. "
            "Never fabricate flood extent, population counts, rescue routes, satellite analyses, alerts, or infrastructure damage. "
            "Clearly separate Verified Facts vs Model Estimates vs Unavailable Data, cite sources & freshness timestamps, and note DEMO DATA if is_demo=true."
        )
        llm_context = {
            "active_incident_id": inc.id if inc else None,
            "is_demo": bool(inc and inc.is_demo),
            "active_settlement": active_settlement,
            "tool_outputs": {k: v["data"] for k, v in tool_outputs.items()},
            "predictive_risk": predictive_risk,
            "rescue_plans": rescue_plans,
            "recent_conversation": history_messages[-4:],
        }
        user_prompt = (
            f"QUESTION: {question}\n\n"
            f"GROUNDED_CONTEXT:\n{json.dumps(llm_context, default=str)}\n\n"
            f"GUIDANCE_CHUNKS:\n{json.dumps(rag_chunks, default=str)}"
        )
        llm_res = await generate_llm_completion(sys_prompt, user_prompt)
        if llm_res.get("status") == "ok" and llm_res.get("text"):
            final_answer = llm_res["text"]
            mode = f"llm:{llm_res.get('provider')}"
        else:
            llm_error = llm_res.get("error")

    workspace_actions = _build_workspace_actions(inc, active_settlement, tool_outputs, flags)
    proposed_actions = _maybe_stage_critical_proposals(
        db=db,
        inc=inc,
        question=question,
        owner_key=owner_key,
        conv_id=conv.id if conv else None,
        active_settlement=active_settlement,
    )

    sources = [
        {
            "type": "database_tool",
            "name": tc["tool_name"],
            "source": tc["source"],
            "freshness_timestamp": tc.get("freshness_timestamp"),
            "incident_id": inc.id if inc else None,
            "is_demo": tc["is_demo"],
        }
        for tc in tool_calls_meta
    ] + [
        {
            "type": "knowledge_base",
            "name": c["document_title"],
            "organization": c["source_organization"],
        }
        for c in rag_chunks
    ]

    if persist and conv:
        user_msg = CopilotMessage(
            id=new_id("cmsg"),
            conversation_id=conv.id,
            role="user",
            content=question,
            tool_calls_json=[],
            metadata_json={"incident_id": inc.id if inc else None},
        )
        asst_msg = CopilotMessage(
            id=new_id("cmsg"),
            conversation_id=conv.id,
            role="assistant",
            content=final_answer,
            tool_calls_json=tool_calls_meta,
            metadata_json={
                "mode": mode,
                "incident_id": inc.id if inc else None,
                "active_settlement": active_settlement,
                "verified_facts": det["verified_facts"],
                "estimates": det["estimates"],
                "unavailable_information": det["unavailable"],
                "workspace_actions": workspace_actions,
                "proposed_actions": proposed_actions,
                "sources": sources,
            },
        )
        db.add(user_msg)
        db.add(asst_msg)
        conv.incident_id = inc.id if inc else conv.incident_id
        if active_settlement:
            conv.active_settlement_id = active_settlement["id"]
        conv.context_json = {
            "last_incident_id": inc.id if inc else None,
            "last_settlement_id": active_settlement["id"] if active_settlement else None,
            "last_settlement_name": active_settlement["name"] if active_settlement else None,
        }
        conv.updated_at = datetime.now(timezone.utc)
        db.commit()

    return {
        "status": "ok" if inc or tool_outputs else "no_incident",
        "mode": mode,
        "conversation_id": conv.id if conv else None,
        "incident_id": inc.id if inc else None,
        "active_settlement": active_settlement,
        "is_demo": bool(inc and inc.is_demo),
        "answer": final_answer,
        "verified_facts": det["verified_facts"],
        "estimates": det["estimates"],
        "unavailable_information": det["unavailable"],
        "sources": sources,
        "tool_calls": tool_calls_meta,
        "workspace_actions": workspace_actions,
        "proposed_actions": proposed_actions,
        "predictive_risk": predictive_risk,
        "rescue_plans": rescue_plans,
        "monitoring_events": monitoring.get("events", [])[:5] if monitoring else [],
        "llm": llm_status,
        "llm_error": llm_error,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
