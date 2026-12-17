from typing import Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import (
    UserRole,
    get_current_role,
    require_operator,
    require_operator_or_field_team,
)
from app.models.operations import KnowledgeDocument
from app.providers.llm import get_llm_status
from app.schemas.copilot import (
    ActionDecisionRequest,
    ConversationCreateRequest,
    CopilotQueryRequest,
    FieldReportAnalyzeRequest,
    KnowledgeCreateRequest,
    ToolInvokeRequest,
)
from app.services import copilot_actions, copilot_service, copilot_tools

router = APIRouter(prefix="/api/copilot", tags=["copilot"])


def _owner(role: UserRole, x_user_id: Optional[str]) -> str:
    return copilot_actions.resolve_owner_key(role.value, x_user_id)


@router.get("/status")
def copilot_status():
    return {
        **get_llm_status(),
        "version": "2.0",
        "tool_count": len(copilot_tools.TOOL_REGISTRY),
    }


@router.post("/query")
async def query_copilot(
    payload: CopilotQueryRequest,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
):
    owner_key = _owner(role, x_user_id)
    try:
        return await copilot_service.ask_copilot(
            db=db,
            question=payload.question,
            incident_id=payload.incident_id,
            conversation_id=payload.conversation_id,
            owner_key=owner_key,
            actor_role=role.value,
            persist=True,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.get("/tools")
def list_copilot_tools():
    return {"tools": copilot_tools.list_tools()}


@router.post("/tools/{tool_name}")
def invoke_copilot_tool(
    tool_name: str,
    payload: ToolInvokeRequest,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    if tool_name == "generate_situation_report":
        require_operator_or_field_team(role)
    try:
        return copilot_tools.execute_tool(
            db=db,
            tool_name=tool_name,
            incident_id=payload.incident_id,
            params=payload.params,
            actor_role=role.value,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/conversations")
def list_copilot_conversations(
    limit: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
):
    owner_key = _owner(role, x_user_id)
    return {"conversations": copilot_actions.list_conversations(db, owner_key, limit=limit)}


@router.post("/conversations")
def create_copilot_conversation(
    payload: ConversationCreateRequest,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
):
    owner_key = _owner(role, x_user_id)
    conv = copilot_actions.create_conversation(
        db=db,
        owner_key=owner_key,
        incident_id=payload.incident_id,
        title=payload.title,
    )
    return {
        "id": conv.id,
        "title": conv.title,
        "incident_id": conv.incident_id,
        "active_settlement_id": conv.active_settlement_id,
        "created_at": conv.created_at.isoformat(),
    }


@router.get("/conversations/{conversation_id}")
def get_copilot_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
):
    owner_key = _owner(role, x_user_id)
    detail = copilot_actions.get_conversation_detail(db, conversation_id, owner_key)
    if not detail:
        raise HTTPException(status_code=404, detail="Conversation not found or access denied.")
    return detail


@router.delete("/conversations/{conversation_id}")
def delete_copilot_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
):
    owner_key = _owner(role, x_user_id)
    deleted = copilot_actions.delete_conversation(db, conversation_id, owner_key)
    if not deleted:
        raise HTTPException(status_code=404, detail="Conversation not found or access denied.")
    return {"status": "deleted", "conversation_id": conversation_id}


@router.get("/actions")
def list_copilot_action_proposals(
    incident_id: Optional[str] = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
):
    owner_key = _owner(role, x_user_id)
    return {"actions": copilot_actions.list_action_proposals(db, owner_key, incident_id=incident_id, limit=limit)}


@router.post("/actions/{proposal_id}/approve")
def approve_copilot_action(
    proposal_id: str,
    payload: Optional[ActionDecisionRequest] = None,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator(role)
    try:
        return copilot_actions.approve_and_execute_proposal(
            db=db,
            proposal_id=proposal_id,
            actor_role=role.value,
            note=payload.note if payload else None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/actions/{proposal_id}/reject")
def reject_copilot_action(
    proposal_id: str,
    payload: Optional[ActionDecisionRequest] = None,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator(role)
    try:
        return copilot_actions.reject_proposal(
            db=db,
            proposal_id=proposal_id,
            actor_role=role.value,
            note=payload.note if payload else None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/monitoring")
def get_copilot_monitoring(
    incident_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    return copilot_tools.get_monitoring_digest(db, incident_id=incident_id)


@router.get("/predictive-risk")
def get_copilot_predictive_risk(
    incident_id: str = Query(...),
    db: Session = Depends(get_db),
):
    return copilot_tools.analyze_predictive_risk(db, incident_id=incident_id)


@router.get("/rescue-plan")
def get_copilot_rescue_plan(
    incident_id: str = Query(...),
    settlement_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    return copilot_tools.build_rescue_plan(db, incident_id=incident_id, settlement_id=settlement_id)


@router.post("/field-report/analyze")
def analyze_field_report(
    payload: FieldReportAnalyzeRequest,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    if payload.submit:
        require_operator_or_field_team(role)
    try:
        return copilot_tools.parse_and_validate_field_report(
            db=db,
            incident_id=payload.incident_id,
            raw_text=payload.raw_text,
            reporter_name=payload.reporter_name,
            lat=payload.lat,
            lon=payload.lon,
            attachments=payload.attachments,
            submit=payload.submit,
            actor_role=role.value,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/knowledge")
def list_knowledge_documents(
    q: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    copilot_service.seed_default_knowledge_base(db)
    docs = db.execute(select(KnowledgeDocument)).scalars().all()
    if q:
        chunks = copilot_service.search_knowledge_chunks(db, q, top_k=6)
        return {"documents": len(docs), "matched_chunks": chunks}
    return {
        "documents": [
            {
                "id": d.id,
                "title": d.title,
                "category": d.category,
                "source_organization": d.source_organization,
                "source_url": d.source_url,
                "published_year": d.published_year,
            }
            for d in docs
        ]
    }


@router.post("/knowledge")
def add_knowledge(
    payload: KnowledgeCreateRequest,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator(role)
    return copilot_service.add_knowledge_document(
        db=db,
        title=payload.title,
        category=payload.category,
        source_organization=payload.source_organization,
        content=payload.content,
        source_url=payload.source_url,
    )
