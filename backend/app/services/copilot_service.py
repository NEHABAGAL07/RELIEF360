"""
Thin orchestrator & backward-compatible public API for RELIEF360 Copilot v1 services.
Delegates implementation to `app.services.copilot_v1.*` while preserving test patch hooks
(`get_llm_status`, `generate_llm_completion`, `seed_default_knowledge_base`).
"""
from datetime import datetime, timezone
import json
from typing import Any, Dict, List, Optional
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.incident import new_id
from app.models.operations import CopilotConversation, CopilotMessage
from app.providers.llm import generate_llm_completion, get_llm_status
from app.services import copilot_actions, copilot_tools
from app.services.copilot_v1.knowledge import (
    DEFAULT_GUIDELINES,
    add_knowledge_document,
    search_knowledge_chunks as _search_knowledge_chunks_impl,
    seed_default_knowledge_base,
)
from app.services.copilot_v1.proposals import (
    build_workspace_actions as _build_workspace_actions,
    maybe_stage_critical_proposals as _maybe_stage_critical_proposals,
)
from app.services.copilot_v1.query_routing import (
    resolve_active_settlement as _resolve_active_settlement,
    resolve_target_incident as _resolve_target_incident,
    select_tools_for_query as _select_tools_for_query,
)
from app.services.copilot_v1.synthesis import build_facts_and_answer as _build_facts_and_answer


def search_knowledge_chunks(db: Session, query: str, top_k: int = 3) -> List[Dict[str, Any]]:
    return _search_knowledge_chunks_impl(
        db=db,
        query=query,
        top_k=top_k,
        seed_fn=seed_default_knowledge_base,
    )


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


__all__ = [
    "DEFAULT_GUIDELINES",
    "_build_facts_and_answer",
    "_build_workspace_actions",
    "_maybe_stage_critical_proposals",
    "_resolve_active_settlement",
    "_resolve_target_incident",
    "_select_tools_for_query",
    "add_knowledge_document",
    "ask_copilot",
    "generate_llm_completion",
    "get_llm_status",
    "search_knowledge_chunks",
    "seed_default_knowledge_base",
]
