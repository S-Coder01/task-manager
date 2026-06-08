from fastapi import WebSocket, WebSocketDisconnect, APIRouter
from typing import Dict
from app.core.security import get_current_user_direct
from app.db.models import UserInfo

router = APIRouter()

class ConnectionManager:
    def __init__(self):
        self.active: Dict[int, WebSocket] = {}

    async def connect(self, websocket: WebSocket, user: UserInfo):
        await websocket.accept()
        self.active[user.id] = websocket

    def disconnect(self, user_id: int):
        self.active.pop(user_id, None)

    async def send_personal(self, message: dict, user_id: int):
        if user_id in self.active:
            await self.active[user_id].send_json(message)

    async def broadcast(self, message: dict):
        for ws in self.active.values():
            await ws.send_json(message)

manager = ConnectionManager()

@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=1008)
        return
    try:
        user = await get_current_user_direct(token)
    except Exception:
        await websocket.close(code=1008)
        return
    await manager.connect(websocket, user)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(user.id)