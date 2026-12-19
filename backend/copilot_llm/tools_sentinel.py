import asyncio
from typing import Any, Dict, Optional
from sqlalchemy import select

from app.models.operations import KnowledgeChunk, KnowledgeDocument
from app.services import (
    command_center_service,
    copilot_service,
    incident_service,
    satellite_pipeline_service,
)
from copilot_llm.context_manager import CopilotMapAction, sanitize_untrusted_text
from copilot_llm.tool_schemas import (
    ArchiveSearchArgs,
    IncidentScopedArgs,
    MapContextArgs,
    SessionFactory,
    SitrepArgs,
    _ReadOnlySessionCtx,
    register_tool,
)


@register_tool(
    name="get_satellite_products",
    description="Check discovered/downloaded Sentinel satellite scenes and flood validation accuracy metrics for an incident.",
    status_label="Checking satellite imagery metadata...",
    args_model=IncidentScopedArgs,
)
def _tool_get_satellite_products(args: Dict[str, Any], sf: Optional[SessionFactory]) -> Dict[str, Any]:
    p = IncidentScopedArgs(**args)
    with _ReadOnlySessionCtx(sf) as db:
        scenes = satellite_pipeline_service.list_incident_scenes(db, p.incident_id)
        vals = satellite_pipeline_service.list_validation_runs(db, p.incident_id)
        return {
            "incident_id": p.incident_id,
            "scenes_count": len(scenes),
            "scenes": [
                {
                    "id": s.id,
                    "scene_id": s.scene_id,
                    "sensor": s.sensor,
                    "role": s.role,
                    "acquisition_time": s.acquisition_time.isoformat() if s.acquisition_time else None,
                    "polarization": s.polarization,
                    "cloud_cover_pct": s.cloud_cover_pct,
                    "download_status": s.download_status,
                    "is_demo": s.is_demo,
                }
                for s in scenes[:15]
            ],
            "validation_runs": [
                {
                    "id": v.id,
                    "iou": getattr(v, "iou", None),
                    "f1_score": getattr(v, "f1_score", None),
                    "precision": getattr(v, "precision", None),
                    "recall": getattr(v, "recall", None),
                }
                for v in vals[:5]
            ],
        }


@register_tool(
    name="search_disaster_archive",
    description="Search historical disaster archive incidents and NDMA/IRS SOP knowledge chunks (strictly read-only).",
    status_label="Searching disaster archive and SOPs...",
    args_model=ArchiveSearchArgs,
)
def _tool_search_disaster_archive(args: Dict[str, Any], sf: Optional[SessionFactory]) -> Dict[str, Any]:
    p = ArchiveSearchArgs(**args)
    with _ReadOnlySessionCtx(sf) as db:
        hist = incident_service.list_incidents(
            db=db,
            q=p.query,
            hazard=p.hazard,
            state=p.state,
            mode="historical",
            page=1,
            page_size=p.limit,
        )
        rows = db.execute(select(KnowledgeChunk, KnowledgeDocument).join(KnowledgeDocument)).all()
        q_tokens = {w.lower() for w in (p.query or p.hazard or "").split() if len(w) >= 3}
        matched_chunks = []
        for chk, doc in rows:
            hay = f"{doc.title} {chk.content}".lower()
            overlap = sum(1 for tok in q_tokens if tok in hay)
            if overlap > 0 or not q_tokens:
                matched_chunks.append(
                    {
                        "document_title": doc.title,
                        "source_organization": doc.source_organization,
                        "content": sanitize_untrusted_text(chk.content, max_len=400),
                        "score": overlap,
                    }
                )
        matched_chunks.sort(key=lambda item: item["score"], reverse=True)
        if not matched_chunks:
            matched_chunks = [
                {
                    "document_title": g["title"],
                    "source_organization": g["source_organization"],
                    "content": g["chunks"][0],
                    "score": 0,
                }
                for g in copilot_service.DEFAULT_GUIDELINES
            ]
        return {
            "historical_total": hist.total,
            "historical_incidents": [
                {
                    "id": it.id,
                    "name": it.name,
                    "hazard_type": it.hazard_type,
                    "state": it.state,
                    "district": it.district,
                    "severity": it.severity,
                    "is_demo": it.is_demo,
                }
                for it in hist.items
            ],
            "sop_guidelines": matched_chunks[:4],
        }


@register_tool(
    name="generate_situation_report",
    description="Synthesize a read-only official operational Situation Report (SITREP) for the nation or selected incident.",
    status_label="Compiling situation report (read-only)...",
    args_model=SitrepArgs,
    cache_ttl=30.0,
)
async def _tool_generate_situation_report(args: Dict[str, Any], sf: Optional[SessionFactory]) -> Dict[str, Any]:
    p = SitrepArgs(**args)

    def _run_sync() -> Dict[str, Any]:
        with _ReadOnlySessionCtx(sf) as db:
            import asyncio as _asyncio

            loop = _asyncio.new_event_loop()
            try:
                return loop.run_until_complete(
                    command_center_service.build_or_get_situation_report(
                        db=db,
                        incident_id=p.incident_id,
                        include_demo=p.include_demo,
                        persist=False,
                    )
                )
            finally:
                loop.close()

    try:
        rpt = await asyncio.to_thread(_run_sync)
        return rpt
    except ValueError as exc:
        return {"status": "not_found", "error": str(exc)}


@register_tool(
    name="get_map_context",
    description="Get compact geospatial layer counts, incident centroids, bounding boxes, and observation metadata (no huge GeoJSONs).",
    status_label="Inspecting live GIS map layers...",
    args_model=MapContextArgs,
)
def _tool_get_map_context(args: Dict[str, Any], sf: Optional[SessionFactory]) -> Dict[str, Any]:
    p = MapContextArgs(**args)
    with _ReadOnlySessionCtx(sf) as db:
        layers_resp = command_center_service.get_national_map_layers(
            db=db, include_demo=p.include_demo, state=p.state, hazard=p.hazard
        )
        layer_summary = {
            lid: {
                "status": col.get("status"),
                "count": len(col.get("features") or []),
            }
            for lid, col in (layers_resp.get("layers") or {}).items()
        }
        inc = incident_service.get_incident(db, p.incident_id) if p.incident_id else None
        return {
            "default_center": layers_resp.get("default_center"),
            "default_zoom": layers_resp.get("default_zoom"),
            "observation_summary": layers_resp.get("observation_summary"),
            "layer_counts": layer_summary,
            "selected_incident": (
                {
                    "id": inc.id,
                    "name": inc.name,
                    "centroid": inc.centroid,
                    "bbox": inc.bbox,
                    "state": inc.state,
                    "district": inc.district,
                }
                if inc
                else None
            ),
        }


@register_tool(
    name="propose_map_action",
    description=(
        "Emit a validated non-destructive map UI action for the frontend "
        "(focus_location, select_incident, toggle_layer, show_rescue_route, open_impact_assessment)."
    ),
    status_label="Preparing map action...",
    args_model=CopilotMapAction,
    cache_ttl=0.0,
    is_ui_intent=True,
)
def _tool_propose_map_action(args: Dict[str, Any], sf: Optional[SessionFactory]) -> Dict[str, Any]:
    action = CopilotMapAction(**args)
    return {
        "emitted_to_ui": True,
        "action": action.model_dump(),
    }
