from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.incident import AppNotification, DisasterIncident, new_id
from app.models.operations import (
    CopilotActionProposal,
    CopilotConversation,
    CopilotMessage,
)
from app.services import (
    mission_service,
    report_service,
    resource_service,
)
from app.services.incident_service import record_audit
from app.services.realtime_service import ws_hub


def resolve_owner_key(role_value: str, user_id: Optional[str] = None) -> str:
    clean_uid = (user_id or "").strip()[:64]
    return f"{role_value}:{clean_uid}" if clean_uid else role_value


def create_conversation(
    db: Session,
    owner_key: str,
    incident_id: Optional[str] = None,
    title: Optional[str] = None,
) -> CopilotConversation:
    inc = db.get(DisasterIncident, incident_id) if incident_id else None
    conv = CopilotConversation(
        id=new_id("conv"),
        owner_key=owner_key,
        title=(title or (f"{inc.name} Ops" if inc else "Disaster Response Session"))[:250],
        incident_id=inc.id if inc else None,
        context_json={},
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


def list_conversations(db: Session, owner_key: str, limit: int = 30) -> List[Dict[str, Any]]:
    rows = db.execute(
        select(CopilotConversation)
        .where(CopilotConversation.owner_key == owner_key)
        .order_by(desc(CopilotConversation.updated_at))
        .limit(limit)
    ).scalars().all()
    return [
        {
            "id": c.id,
            "title": c.title,
            "incident_id": c.incident_id,
            "active_settlement_id": c.active_settlement_id,
            "created_at": c.created_at.isoformat(),
            "updated_at": c.updated_at.isoformat(),
        }
        for c in rows
    ]


def get_conversation_detail(
    db: Session, conversation_id: str, owner_key: str
) -> Optional[Dict[str, Any]]:
    conv = db.get(CopilotConversation, conversation_id)
    if not conv or conv.owner_key != owner_key:
        return None
    messages = db.execute(
        select(CopilotMessage)
        .where(CopilotMessage.conversation_id == conversation_id)
        .order_by(CopilotMessage.created_at)
    ).scalars().all()
    proposals = db.execute(
        select(CopilotActionProposal)
        .where(CopilotActionProposal.conversation_id == conversation_id)
        .order_by(desc(CopilotActionProposal.created_at))
    ).scalars().all()
    return {
        "id": conv.id,
        "title": conv.title,
        "incident_id": conv.incident_id,
        "active_settlement_id": conv.active_settlement_id,
        "context": conv.context_json or {},
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "tool_calls": m.tool_calls_json or [],
                "metadata": m.metadata_json or {},
                "created_at": m.created_at.isoformat(),
            }
            for m in messages
        ],
        "proposals": [serialize_proposal(p) for p in proposals],
    }


def delete_conversation(db: Session, conversation_id: str, owner_key: str) -> bool:
    conv = db.get(CopilotConversation, conversation_id)
    if not conv or conv.owner_key != owner_key:
        return False
    db.delete(conv)
    db.commit()
    return True


def serialize_proposal(p: CopilotActionProposal) -> Dict[str, Any]:
    return {
        "id": p.id,
        "conversation_id": p.conversation_id,
        "incident_id": p.incident_id,
        "risk_tier": p.risk_tier,
        "action_type": p.action_type,
        "title": p.title,
        "target_location": p.target_location,
        "resources_involved": p.resources_involved or [],
        "expected_impact": p.expected_impact,
        "warnings": p.warnings or [],
        "payload_json": p.payload_json or {},
        "requires_approval": p.requires_approval,
        "status": p.status,
        "execution_result_json": p.execution_result_json,
        "decided_by": p.decided_by,
        "decided_at": p.decided_at.isoformat() if p.decided_at else None,
        "created_at": p.created_at.isoformat(),
    }


def create_action_proposal(
    db: Session,
    incident_id: str,
    owner_key: str,
    action_type: str,
    title: str,
    expected_impact: str,
    payload: Dict[str, Any],
    conversation_id: Optional[str] = None,
    target_location: Optional[str] = None,
    resources_involved: Optional[List[str]] = None,
    warnings: Optional[List[str]] = None,
    risk_tier: str = "critical",
) -> CopilotActionProposal:
    proposal = CopilotActionProposal(
        id=new_id("act"),
        conversation_id=conversation_id,
        incident_id=incident_id,
        owner_key=owner_key,
        risk_tier=risk_tier,
        action_type=action_type,
        title=title[:250],
        target_location=target_location[:250] if target_location else None,
        resources_involved=resources_involved or [],
        expected_impact=expected_impact,
        warnings=warnings or [],
        payload_json=payload,
        requires_approval=(risk_tier == "critical"),
        status="pending_approval",
    )
    db.add(proposal)
    db.flush()
    return proposal


def list_action_proposals(
    db: Session, owner_key: str, incident_id: Optional[str] = None, limit: int = 30
) -> List[Dict[str, Any]]:
    stmt = (
        select(CopilotActionProposal)
        .where(CopilotActionProposal.owner_key == owner_key)
        .order_by(desc(CopilotActionProposal.created_at))
    )
    if incident_id:
        stmt = stmt.where(CopilotActionProposal.incident_id == incident_id)
    rows = db.execute(stmt.limit(limit)).scalars().all()
    return [serialize_proposal(p) for p in rows]


def approve_and_execute_proposal(
    db: Session,
    proposal_id: str,
    actor_role: str = "operator",
    note: Optional[str] = None,
) -> Dict[str, Any]:
    proposal = db.get(CopilotActionProposal, proposal_id)
    if not proposal:
        raise ValueError("Action proposal not found.")
    if proposal.status != "pending_approval":
        raise RuntimeError(f"Action proposal already '{proposal.status}' and cannot be executed twice.")

    payload = proposal.payload_json or {}
    inc_id = proposal.incident_id
    result: Dict[str, Any] = {}

    try:
        if proposal.action_type == "allocate_resource":
            result = resource_service.allocate_resource(
                db=db,
                incident_id=inc_id,
                resource_id=str(payload["resource_id"]),
                quantity=int(payload["quantity"]),
                target_settlement_id=payload.get("target_settlement_id"),
                notes=note or f"Approved via Copilot proposal {proposal.id}",
                actor_role=actor_role,
            )
        elif proposal.action_type == "assign_team":
            msn = mission_service.create_mission(
                db=db,
                incident_id=inc_id,
                title=str(payload.get("mission_title") or proposal.title),
                target_settlement_id=payload.get("target_settlement_id"),
                assigned_team_id=payload.get("team_id"),
                priority_level=str(payload.get("priority_level") or "high"),
                notes=note or payload.get("notes"),
                actor_role=actor_role,
            )
            if payload.get("team_id"):
                mission_service.update_team(
                    db=db,
                    incident_id=inc_id,
                    team_id=str(payload["team_id"]),
                    status="deployed",
                    actor_role=actor_role,
                )
            result = {"mission": msn}
        elif proposal.action_type == "update_mission_status":
            updated = mission_service.update_mission(
                db=db,
                incident_id=inc_id,
                mission_id=str(payload["mission_id"]),
                status=payload.get("status"),
                assigned_team_id=payload.get("assigned_team_id"),
                notes=note or payload.get("notes"),
                actor_role=actor_role,
            )
            if not updated:
                raise ValueError("Target rescue mission not found.")
            result = {"mission": updated}
        elif proposal.action_type == "publish_alert":
            ntf = AppNotification(
                id=new_id("ntf"),
                incident_id=inc_id,
                target_role="operator",
                severity=str(payload.get("severity") or "high"),
                title=str(payload.get("title") or proposal.title),
                message=str(payload.get("message") or proposal.expected_impact),
                metadata_json={"proposal_id": proposal.id, "approved_by": actor_role},
            )
            db.add(ntf)
            db.flush()
            ws_hub.emit_sync(
                "operational_alert_published",
                {"notification_id": ntf.id, "title": ntf.title, "severity": ntf.severity},
                incident_id=inc_id,
            )
            result = {"notification_id": ntf.id, "title": ntf.title}
        elif proposal.action_type == "confirm_evacuation_plan":
            msn = mission_service.create_mission(
                db=db,
                incident_id=inc_id,
                title=str(payload.get("title") or proposal.title),
                target_settlement_id=payload.get("target_settlement_id"),
                assigned_team_id=payload.get("team_id"),
                priority_level="critical",
                notes=note or f"Human-authorized evacuation staging ({proposal.id}).",
                actor_role=actor_role,
            )
            result = {"evacuation_mission": msn, "authorized_by": actor_role}
        elif proposal.action_type == "generate_report":
            rpt = report_service.generate_situation_report(
                db=db, incident_id=inc_id, actor_role=actor_role
            )
            result = {"report_id": rpt.id, "title": rpt.title}
        else:
            raise ValueError(f"Unsupported action type: {proposal.action_type}")

        proposal.status = "executed"
        proposal.execution_result_json = result
        proposal.decided_by = actor_role
        proposal.decided_at = datetime.now(timezone.utc)
        record_audit(
            db,
            action="copilot_action_executed",
            entity_type="CopilotActionProposal",
            entity_id=proposal.id,
            incident_id=inc_id,
            actor_role=actor_role,
            details={"action_type": proposal.action_type, "note": note},
        )
        db.commit()
        db.refresh(proposal)
        return serialize_proposal(proposal)
    except Exception as exc:
        proposal.status = "failed"
        proposal.execution_result_json = {"error": str(exc)}
        proposal.decided_by = actor_role
        proposal.decided_at = datetime.now(timezone.utc)
        db.commit()
        raise


def reject_proposal(
    db: Session,
    proposal_id: str,
    actor_role: str = "operator",
    note: Optional[str] = None,
) -> Dict[str, Any]:
    proposal = db.get(CopilotActionProposal, proposal_id)
    if not proposal:
        raise ValueError("Action proposal not found.")
    if proposal.status != "pending_approval":
        raise RuntimeError(f"Action proposal is already '{proposal.status}'.")
    proposal.status = "rejected"
    proposal.execution_result_json = {"rejected_reason": note or "Rejected by operator."}
    proposal.decided_by = actor_role
    proposal.decided_at = datetime.now(timezone.utc)
    record_audit(
        db,
        action="copilot_action_rejected",
        entity_type="CopilotActionProposal",
        entity_id=proposal.id,
        incident_id=proposal.incident_id,
        actor_role=actor_role,
        details={"action_type": proposal.action_type, "note": note},
    )
    db.commit()
    db.refresh(proposal)
    return serialize_proposal(proposal)
