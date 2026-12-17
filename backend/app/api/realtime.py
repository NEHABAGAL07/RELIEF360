from typing import Optional
from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from app.core.security import check_ws_token
from app.services.realtime_service import ws_hub

router = APIRouter(tags=["realtime"])


def _check_ws_auth(token: Optional[str]) -> bool:
    return check_ws_token(token)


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
