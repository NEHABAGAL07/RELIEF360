import asyncio
from collections import deque
from datetime import datetime, timezone
import logging
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, classify_database_error, get_db
from app.core.security import UserRole, check_ws_token, get_current_role, require_operator
from app.schemas.command_center import (
    ActivityFeedOut,
    CriticalIntelligenceOut,
    NationalOverviewOut,
    OperationsStatusOut,
    SituationReportGenerateRequest,
    SituationReportOut,
    SituationReportReviewRequest,
)
from app.services import command_center_service, priority_service

logger = logging.getLogger("relief360.command_center.ws")

router = APIRouter(prefix="/api/command-center", tags=["command-center"])


@router.get("/overview", response_model=NationalOverviewOut)
def read_national_overview(
    include_demo: bool = Query(default=True),
    incident_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    return command_center_service.get_national_overview(
        db=db,
        include_demo=include_demo,
        incident_id=incident_id,
    )


@router.get("/map-layers")
def read_national_map_layers(
    include_demo: bool = Query(default=True),
    hazard: Optional[str] = Query(default=None),
    severity: Optional[str] = Query(default=None),
    state: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None, max_length=200),
    db: Session = Depends(get_db),
):
    return command_center_service.get_national_map_layers(
        db=db,
        include_demo=include_demo,
        hazard=hazard,
        severity=severity,
        state=state,
        q=q,
    )


@router.get("/intelligence", response_model=CriticalIntelligenceOut)
def read_critical_intelligence(
    include_demo: bool = Query(default=True),
    incident_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    return priority_service.compute_national_intelligence(
        db=db,
        include_demo=include_demo,
        incident_id=incident_id,
    )


@router.get("/activity", response_model=ActivityFeedOut)
def read_activity_feed(
    include_demo: bool = Query(default=True),
    incident_id: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    return command_center_service.get_activity_feed(
        db=db,
        include_demo=include_demo,
        incident_id=incident_id,
        limit=limit,
    )


@router.get("/operations-status", response_model=OperationsStatusOut)
def read_operations_status(
    include_demo: bool = Query(default=True),
    incident_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    return command_center_service.get_operations_status(
        db=db,
        include_demo=include_demo,
        incident_id=incident_id,
    )


@router.get("/situation-report", response_model=SituationReportOut)
async def read_situation_report(
    include_demo: bool = Query(default=True),
    incident_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    try:
        return await command_center_service.build_or_get_situation_report(
            db=db,
            incident_id=incident_id,
            include_demo=include_demo,
            persist=False,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/situation-report/generate", response_model=SituationReportOut)
async def generate_situation_report(
    payload: Optional[SituationReportGenerateRequest] = None,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator(role)
    req = payload or SituationReportGenerateRequest()
    try:
        return await command_center_service.build_or_get_situation_report(
            db=db,
            incident_id=req.incident_id,
            include_demo=req.include_demo,
            persist=True,
            actor_role=role.value,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/situation-report/{report_id}/review", response_model=SituationReportOut)
def review_situation_report(
    report_id: str,
    payload: SituationReportReviewRequest,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    require_operator(role)
    updated = command_center_service.mark_situation_report_reviewed(
        db=db,
        report_id=report_id,
        reviewed_by=payload.reviewed_by,
        actor_role=role.value,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Situation report not found.")
    return updated


def _fetch_activity_json(include_demo: bool, incident_id: Optional[str]) -> dict:
    with SessionLocal() as db:
        feed = command_center_service.get_activity_feed(
            db=db,
            include_demo=include_demo,
            incident_id=incident_id,
            limit=50,
        )
        return ActivityFeedOut(**feed).model_dump(mode="json")


@router.websocket("/ws")
async def command_center_activity_ws(
    websocket: WebSocket,
    include_demo: bool = True,
    incident_id: Optional[str] = None,
    token: Optional[str] = Query(default=None),
):
    """
    Real-time Command Center activity stream backed strictly by PostgreSQL records.
    Emits an initial snapshot followed by newly persisted DB events without simulating fake events.
    """
    if not check_ws_token(token):
        await websocket.close(code=1008)
        return
    await websocket.accept()
    seen_ids: set[str] = set()
    seen_order: deque[str] = deque(maxlen=2000)

    def _track_seen(event_id: str) -> None:
        if event_id in seen_ids:
            return
        if len(seen_order) == seen_order.maxlen:
            oldest = seen_order.popleft()
            seen_ids.discard(oldest)
        seen_order.append(event_id)
        seen_ids.add(event_id)

    async def _send_db_error(context: str, exc: Exception) -> None:
        info = classify_database_error(exc)
        logger.warning("%s (%s): %s", context, info["log_category"], info["safe_detail"])
        await websocket.send_json({
            "type": "error",
            "error_code": info["error_code"],
            "detail": info["user_message"],
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })

    try:
        initial: Optional[dict] = None
        try:
            initial = await asyncio.to_thread(_fetch_activity_json, include_demo, incident_id)
        except Exception as exc:
            await _send_db_error("WS initial activity fetch failed", exc)

        if initial is not None:
            for ev in initial["events"]:
                _track_seen(ev["id"])
            await websocket.send_json({"type": "snapshot", **initial})

        while True:
            force_refresh = False
            try:
                msg = await asyncio.wait_for(websocket.receive_text(), timeout=10.0)
                if msg.strip().lower() == "refresh":
                    force_refresh = True
            except asyncio.TimeoutError:
                pass

            latest: Optional[dict] = None
            try:
                latest = await asyncio.to_thread(_fetch_activity_json, include_demo, incident_id)
            except Exception as exc:
                await _send_db_error("WS activity poll failed", exc)
                continue

            if force_refresh:
                for ev in latest["events"]:
                    _track_seen(ev["id"])
                await websocket.send_json({"type": "snapshot", **latest})
            else:
                new_events = [ev for ev in latest["events"] if ev["id"] not in seen_ids]
                if new_events:
                    for ev in new_events:
                        _track_seen(ev["id"])
                    await websocket.send_json({
                        "type": "events",
                        "generated_at": latest["generated_at"],
                        "events": new_events,
                    })
                else:
                    await websocket.send_json({
                        "type": "heartbeat",
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    })
    except WebSocketDisconnect:
        return
