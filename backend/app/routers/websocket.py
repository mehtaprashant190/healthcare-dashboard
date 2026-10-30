from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from typing import Set
import json
import asyncio

from app.services.simulation_service import simulation_service
from app.services.secure_store import session_user

router = APIRouter(tags=["WebSocket Real-Time Stream"])


class ConnectionManager:
    def __init__(self):
        self.active_connections: Set[WebSocket] = set()

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.add(websocket)

    def disconnect(self, websocket: WebSocket):
        self.active_connections.discard(websocket)

    async def broadcast(self, message: dict):
        if not self.active_connections:
            return

        payload = json.dumps(message)
        dead_connections = []
        for connection in list(self.active_connections):
            try:
                await connection.send_text(payload)
            except Exception:
                dead_connections.append(connection)

        for dead in dead_connections:
            self.disconnect(dead)


ws_manager = ConnectionManager()


# Register broadcast hook with simulation service
async def ws_broadcast_handler(event_data: dict):
    await ws_manager.broadcast(event_data)

simulation_service.register_broadcast_callback(ws_broadcast_handler)


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """
    Bidirectional real-time WebSocket channel.
    Streams live dynamic queue updates, doctor workloads,
    KPI updates, and simulation ticks directly to the React dashboard.
    """
    user = session_user(websocket.cookies.get("clinic_session"))
    if not user or user["role"] not in {"doctor", "nurse", "reception", "admin"}:
        await websocket.close(code=1008)
        return
    await ws_manager.connect(websocket)
    try:
        # Send initial snapshot immediately upon connection
        kpis = simulation_service.calculate_kpis()
        initial_payload = {
            "type": "INITIAL_STATE",
            "payload": {
                "kpis": kpis.model_dump(mode="json"),
                "queue": [p.model_dump(mode="json") for p in simulation_service.queue_mgr.get_waiting_queue()],
                "doctors": [d.model_dump(mode="json") for d in simulation_service.doctor_mgr.get_all_doctors()],
                "simulation": simulation_service.config.model_dump(mode="json"),
            }
        }
        await websocket.send_text(json.dumps(initial_payload))

        while True:
            # Listen for incoming client messages (e.g. ping/pong or client commands)
            data = await websocket.receive_text()
            try:
                msg = json.loads(data)
                action = msg.get("action")
                if action == "PING":
                    await websocket.send_text(json.dumps({"type": "PONG"}))
            except Exception:
                pass

    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception:
        ws_manager.disconnect(websocket)
