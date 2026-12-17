from typing import Optional
from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from app.core.config import get_settings
from app.services.realtime_service import ws_hub

router = APIRouter(tags=["realtime"])


def _check_ws_auth(token: Optional[str]) -> bool:
    settings = get_settings()
    if not settings.auth_required:
        return True
    if not token:
        return False
    return token in {
        t for t in (settings.operator_api_token, settings.field_team_api_token) if t
    }


@router.websocket("/api/ws/incidents")
async def websocket_global_incidents(
    websocket: WebSocket,
    token: Optional[str] = Query(default=None),
):
    if not _check_ws_auth(token):
        await websocket.close(code=1008)
        return
    await ws_hub.connect(websocket, incident_id=None)
    try:
        while True:
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_text('{"event":"pong"}')
    except WebSocketDisconnect:
        ws_hub.disconnect(websocket, incident_id=None)


@router.websocket("/api/ws/incidents/{incident_id}")
async def websocket_incident_updates(
    websocket: WebSocket,
    incident_id: str,
    token: Optional[str] = Query(default=None),
):
    if not _check_ws_auth(token):
        await websocket.close(code=1008)
        return
    await ws_hub.connect(websocket, incident_id=incident_id)
    try:
        while True:
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_text('{"event":"pong"}')
    except WebSocketDisconnect:
        ws_hub.disconnect(websocket, incident_id=incident_id)
