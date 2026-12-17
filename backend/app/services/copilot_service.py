from datetime import datetime, timezone
import json
import re
from typing import Any, Dict, List, Optional
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.geospatial import InfrastructureAsset, RoadSegment, Settlement
from app.models.incident import DisasterIncident, new_id
from app.models.operations import (
    FieldReport,
    KnowledgeChunk,
    KnowledgeDocument,
    OfficialAlert,
    RescueMission,
)
from app.providers.llm import generate_llm_completion, get_llm_status
from app.services import (
    flood_analysis_service,
    incident_service,
    priority_service,
    resource_service,
    route_service,
)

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


# --- Controlled Database / GIS Tool Functions ---

def _tool_isolated_settlements(db: Session, incident_id: str) -> Dict[str, Any]:
    rows = db.execute(select(Settlement).where(Settlement.incident_id == incident_id)).scalars().all()
    isolated = [
        {
            "id": s.id,
            "name": s.name,
            "type": s.settlement_type,
            "exposure_status": s.exposure_status,
            "priority_score": s.priority_score,
        }
        for s in rows
        if s.isolation_status == "isolated"
    ]
    not_analyzed = sum(1 for s in rows if s.isolation_status == "not_analyzed")
    return {
        "total_settlements": len(rows),
        "isolated_count": len(isolated),
        "not_analyzed_count": not_analyzed,
        "isolated_settlements": isolated,
    }


def _tool_inaccessible_roads_bridges(db: Session, incident_id: str) -> Dict[str, Any]:
    roads = db.execute(select(RoadSegment).where(RoadSegment.incident_id == incident_id)).scalars().all()
    bridges = db.execute(
        select(InfrastructureAsset).where(
            InfrastructureAsset.incident_id == incident_id,
            InfrastructureAsset.asset_type == "bridge",
        )
    ).scalars().all()
    blocked_roads = [
        {"id": r.id, "name": r.name, "status": r.operational_status, "flood_exposed": r.flood_exposed}
        for r in roads
        if r.operational_status in ("blocked", "destroyed")
    ]
    exposed_open_roads = [
        {"id": r.id, "name": r.name, "status": r.operational_status}
        for r in roads
        if r.flood_exposed and r.operational_status not in ("blocked", "destroyed")
    ]
    blocked_bridges = [
        {"id": b.id, "name": b.name, "operational_status": b.operational_status, "field_damage_status": b.field_damage_status}
        for b in bridges
        if b.operational_status in ("blocked", "destroyed") or b.field_damage_status in ("damaged", "destroyed")
    ]
    return {
        "blocked_roads": blocked_roads,
        "flood_exposed_open_roads": exposed_open_roads,
        "blocked_or_damaged_bridges": blocked_bridges,
    }


def _tool_verified_exposure(db: Session, incident_id: str) -> Dict[str, Any]:
    return flood_analysis_service.get_detailed_impact_summary(db, incident_id) or {}


def _tool_resource_priorities(db: Session, incident_id: str) -> Dict[str, Any]:
    return {
        "priorities": priority_service.list_priority_assessments(db, incident_id),
        "resource_recommendations": resource_service.recommend_allocations(db, incident_id),
    }


def _tool_rescue_routes(db: Session, incident_id: str) -> Dict[str, Any]:
    routes = route_service.list_routes(db, incident_id)
    return {
        "total_routes": len(routes),
        "feasible_primary": [r for r in routes if r["route_kind"] == "primary" and r["status"] == "feasible"],
        "feasible_alternate": [r for r in routes if r["route_kind"] == "alternate" and r["status"] == "feasible"],
        "no_route_available": [r for r in routes if r["status"] == "no_route_available"],
    }


def _tool_operational_feed(db: Session, incident_id: str) -> Dict[str, Any]:
    missions = db.execute(select(RescueMission).where(RescueMission.incident_id == incident_id)).scalars().all()
    reports = db.execute(
        select(FieldReport).where(FieldReport.incident_id == incident_id).order_by(desc(FieldReport.created_at)).limit(5)
    ).scalars().all()
    alerts = db.execute(
        select(OfficialAlert).where(OfficialAlert.incident_id == incident_id).order_by(desc(OfficialAlert.retrieved_at)).limit(5)
    ).scalars().all()
    return {
        "missions": [{"id": m.id, "title": m.title, "status": m.status, "route_status": m.route_status} for m in missions],
        "recent_field_reports": [{"id": r.id, "type": r.report_type, "summary": r.summary, "verification": r.verification_status} for r in reports],
        "official_alerts": [{"id": a.id, "headline": a.headline, "issuer": a.issuer, "severity": a.severity} for a in alerts],
    }


def _gather_grounded_context(db: Session, incident: DisasterIncident, question: str) -> Dict[str, Any]:
    ql = question.lower()
    tools_used: List[str] = ["incident_record", "data_availability"]
    avail = incident_service.get_data_availability(db, incident.id)

    ctx: Dict[str, Any] = {
        "incident": {
            "id": incident.id,
            "name": incident.name,
            "hazard_type": incident.hazard_type,
            "mode": incident.mode,
            "status": incident.status,
            "severity": incident.severity or "Unspecified",
            "state": incident.state,
            "district": incident.district,
            "is_demo": incident.is_demo,
            "data_role": incident.data_role,
        },
        "data_availability": avail.model_dump() if avail else {},
    }

    broad = any(k in ql for k in ("summary", "summarize", "sitrep", "situation", "report", "overview", "status"))
    if broad or any(k in ql for k in ("isolat", "cut off", "cutoff", "maroon", "settlement", "village")):
        ctx["isolation"] = _tool_isolated_settlements(db, incident.id)
        tools_used.append("connectivity_isolated_settlements")
    if broad or any(k in ql for k in ("road", "bridge", "block", "inaccess", "damage")):
        ctx["road_bridge_access"] = _tool_inaccessible_roads_bridges(db, incident.id)
        tools_used.append("road_and_bridge_status")
    if broad or any(k in ql for k in ("expos", "flood", "area", "population", "hospital", "shelter", "building", "highest")):
        ctx["exposure_summary"] = _tool_verified_exposure(db, incident.id)
        tools_used.append("impact_exposure_summary")
    if broad or any(k in ql for k in ("priorit", "resource", "boat", "ambulance", "medical", "allocat")):
        ctx["priorities_and_resources"] = _tool_resource_priorities(db, incident.id)
        tools_used.append("priority_and_resource_advisory")
    if broad or any(k in ql for k in ("route", "alternate", "path", "corridor", "access")):
        ctx["rescue_routes"] = _tool_rescue_routes(db, incident.id)
        tools_used.append("rescue_routes")
    if broad or any(k in ql for k in ("mission", "field", "alert", "report")):
        ctx["operations_feed"] = _tool_operational_feed(db, incident.id)
        tools_used.append("missions_field_reports_alerts")

    if len(tools_used) == 2:
        ctx["exposure_summary"] = _tool_verified_exposure(db, incident.id)
        ctx["isolation"] = _tool_isolated_settlements(db, incident.id)
        tools_used.extend(["impact_exposure_summary", "connectivity_isolated_settlements"])

    return {"context": ctx, "tools_used": tools_used}


def _build_deterministic_answer(ctx: Dict[str, Any], rag_chunks: List[Dict[str, Any]]) -> Dict[str, Any]:
    inc = ctx["incident"]
    verified_facts: List[str] = []
    estimates: List[str] = []
    unavailable: List[str] = []

    if inc["is_demo"]:
        verified_facts.append(f"DEMO SCENARIO ACTIVE: {inc['name']} (is_demo=true, data_role='demo').")
    else:
        verified_facts.append(f"Incident: {inc['name']} ({inc['hazard_type']}, severity={inc['severity']}, status={inc['status']}).")

    if "isolation" in ctx:
        iso = ctx["isolation"]
        if iso["isolated_count"] > 0:
            names = ", ".join(s["name"] for s in iso["isolated_settlements"])
            verified_facts.append(f"Isolated settlements ({iso['isolated_count']} of {iso['total_settlements']}): {names}.")
        elif iso["not_analyzed_count"] == iso["total_settlements"] and iso["total_settlements"] > 0:
            unavailable.append("Settlement connectivity/isolation has not been analyzed yet.")
        else:
            verified_facts.append(f"No isolated settlements detected among {iso['total_settlements']} tracked settlements.")

    if "road_bridge_access" in ctx:
        rb = ctx["road_bridge_access"]
        if rb["blocked_roads"]:
            verified_facts.append("Blocked/destroyed roads: " + ", ".join(r["name"] or r["id"] for r in rb["blocked_roads"]) + ".")
        if rb["blocked_or_damaged_bridges"]:
            verified_facts.append("Blocked/damaged bridges: " + ", ".join(b["name"] for b in rb["blocked_or_damaged_bridges"]) + ".")
        if rb["flood_exposed_open_roads"]:
            estimates.append("Flood-exposed but currently open roads: " + ", ".join(r["name"] or r["id"] for r in rb["flood_exposed_open_roads"]) + ".")

    if "exposure_summary" in ctx:
        ex = ctx["exposure_summary"]
        fl = ex.get("flood_analysis", {})
        if fl.get("total_area_km2") is not None:
            estimates.append(f"Mapped flood extent: {fl['total_area_km2']} km2 (source: {fl.get('source_data')}, method: {fl.get('processing_method') or fl.get('pipeline_version')}).")
        else:
            unavailable.append("Satellite flood extent analysis has not been executed.")
        pop = ex.get("population", {})
        if pop.get("status") == "completed" and pop.get("total_exposed") is not None:
            estimates.append(f"Estimated exposed population: {pop['total_exposed']} ({pop.get('dataset_name')}).")
        else:
            unavailable.append(f"Population exposure unavailable: {pop.get('methodology') or 'no permitted gridded population raster configured.'}")

    if "rescue_routes" in ctx:
        rt = ctx["rescue_routes"]
        if rt["feasible_alternate"]:
            verified_facts.append(
                "Feasible alternate rescue routes: "
                + "; ".join(f"{r['origin_name']} -> {r['destination_name']} ({r['distance_km']} km)" for r in rt["feasible_alternate"])
                + "."
            )
        if rt["no_route_available"]:
            verified_facts.append(
                "Routes with NO feasible path: "
                + "; ".join(f"{r['origin_name']} -> {r['destination_name']}" for r in rt["no_route_available"])
                + "."
            )

    if "priorities_and_resources" in ctx:
        pr = ctx["priorities_and_resources"]
        pris = pr.get("priorities", [])
        if pris:
            top = pris[:3]
            estimates.append(
                "Top rescue priority settlements: "
                + "; ".join(f"#{p['rank']} {p['settlement_name']} (score {p['total_score']})" for p in top)
                + "."
            )

    lines = []
    if verified_facts:
        lines.append("Verified Operational Records:\n- " + "\n- ".join(verified_facts))
    if estimates:
        lines.append("Model / GIS Estimates:\n- " + "\n- ".join(estimates))
    if unavailable:
        lines.append("Unavailable / Not Analyzed:\n- " + "\n- ".join(unavailable))
    if rag_chunks:
        lines.append("Guidance Reference:\n- " + rag_chunks[0]["content"])

    return {
        "answer": "\n\n".join(lines) if lines else "No operational records available for this query.",
        "verified_facts": verified_facts,
        "estimates": estimates,
        "unavailable": unavailable,
    }


async def ask_copilot(
    db: Session,
    question: str,
    incident_id: Optional[str] = None,
) -> Dict[str, Any]:
    if incident_id:
        inc = db.get(DisasterIncident, incident_id)
    else:
        inc = db.execute(select(DisasterIncident).order_by(desc(DisasterIncident.updated_at))).scalars().first()

    if not inc:
        return {
            "status": "no_incident",
            "answer": "No disaster incident exists in the database yet. Create or seed an incident first.",
            "llm": get_llm_status(),
            "sources": [],
        }

    gathered = _gather_grounded_context(db, inc, question)
    ctx = gathered["context"]
    tools_used = gathered["tools_used"]
    rag_chunks = search_knowledge_chunks(db, question, top_k=3)
    det = _build_deterministic_answer(ctx, rag_chunks)

    llm_status = get_llm_status()
    mode = "grounded_deterministic"
    final_answer = det["answer"]
    llm_error = None

    if llm_status["configured"]:
        sys_prompt = (
            "You are RELIEF360 Copilot, an India-first disaster operations AI assistant. "
            "Answer ONLY from the provided VERIFIED_CONTEXT JSON and GUIDANCE_CHUNKS. "
            "NEVER invent flood extent, population counts, rescue routes, satellite analyses, alerts, or infrastructure damage. "
            "If a metric is null or marked unavailable/not_analyzed, explicitly state it is Unavailable or Not analyzed. "
            "Clearly separate Verified Facts vs Model Estimates vs Unavailable Data, and mention DEMO DATA if is_demo=true."
        )
        user_prompt = (
            f"QUESTION: {question}\n\n"
            f"VERIFIED_CONTEXT:\n{json.dumps(ctx, default=str)}\n\n"
            f"GUIDANCE_CHUNKS:\n{json.dumps(rag_chunks, default=str)}"
        )
        llm_res = await generate_llm_completion(sys_prompt, user_prompt)
        if llm_res.get("status") == "ok" and llm_res.get("text"):
            final_answer = llm_res["text"]
            mode = f"llm:{llm_res.get('provider')}"
        else:
            llm_error = llm_res.get("error")

    sources = [
        {"type": "database_tool", "name": t, "incident_id": inc.id, "is_demo": inc.is_demo}
        for t in tools_used
    ] + [
        {"type": "knowledge_base", "name": c["document_title"], "organization": c["source_organization"]}
        for c in rag_chunks
    ]

    return {
        "status": "ok",
        "mode": mode,
        "incident_id": inc.id,
        "is_demo": inc.is_demo,
        "answer": final_answer,
        "verified_facts": det["verified_facts"],
        "estimates": det["estimates"],
        "unavailable_information": det["unavailable"],
        "sources": sources,
        "llm": llm_status,
        "llm_error": llm_error,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
