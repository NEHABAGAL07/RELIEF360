import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Set
from fastapi import WebSocket

logger = logging.getLogger("relief360.ws")


class RealtimeHub:
    """
    In-process WebSocket hub broadcasting real database-backed operational events
    (incident updates, field reports, mission changes, analytical results, alerts).
    Never emits synthetic or fake events.
    """

    def __init__(self) -> None:
        self._global_clients: Set[WebSocket] = set()
        self._incident_clients: Dict[str, Set[WebSocket]] = {}

    async def connect(self, websocket: WebSocket, incident_id: Optional[str] = None) -> None:
        await websocket.accept()
        if incident_id:
            self._incident_clients.setdefault(incident_id, set()).add(websocket)
        else:
            self._global_clients.add(websocket)

    def disconnect(self, websocket: WebSocket, incident_id: Optional[str] = None) -> None:
        if incident_id and incident_id in self._incident_clients:
            self._incident_clients[incident_id].discard(websocket)
            if not self._incident_clients[incident_id]:
                self._incident_clients.pop(incident_id, None)
        self._global_clients.discard(websocket)

    async def broadcast(
        self,
        event_type: str,
        payload: Dict[str, Any],
        incident_id: Optional[str] = None,
    ) -> None:
        message = json.dumps(
            {
                "event": event_type,
                "incident_id": incident_id,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "payload": payload,
            },
            default=str,
        )
        targets: Set[WebSocket] = set(self._global_clients)
        if incident_id and incident_id in self._incident_clients:
            targets.update(self._incident_clients[incident_id])

        dead: list[tuple[WebSocket, Optional[str]]] = []
        for ws in list(targets):
            try:
                await ws.send_text(message)
            except Exception:
                scope = incident_id if (incident_id and ws in self._incident_clients.get(incident_id, ())) else None
                dead.append((ws, scope))

        for ws, scope in dead:
            self.disconnect(ws, scope)

    def emit_sync(
        self,
        event_type: str,
        payload: Dict[str, Any],
        incident_id: Optional[str] = None,
    ) -> None:
        """Schedule a broadcast safely from synchronous service functions."""
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(self.broadcast(event_type, payload, incident_id=incident_id))
        except RuntimeError:
            # No running event loop (e.g., synchronous pytest or CLI script); skip cleanly.
            return
        except Exception as exc:
            logger.debug("WebSocket emit skipped: %s", exc)


ws_hub = RealtimeHub()
