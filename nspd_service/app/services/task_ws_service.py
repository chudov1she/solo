from __future__ import annotations

import asyncio
from typing import Any

from fastapi import WebSocket

from app.db.session import SessionLocal
import app.services.task_service as task_service


class TaskWsManager:
    def __init__(self) -> None:
        self._clients: set[WebSocket] = set()
        self._loop: asyncio.AbstractEventLoop | None = None

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self._clients.add(websocket)

    def disconnect(self, websocket: WebSocket) -> None:
        self._clients.discard(websocket)

    async def broadcast(self, payload: dict[str, Any]) -> None:
        if not self._clients:
            return
        stale: list[WebSocket] = []
        for websocket in self._clients:
            try:
                await websocket.send_json(payload)
            except Exception:
                stale.append(websocket)
        for websocket in stale:
            self._clients.discard(websocket)

    async def publish_tasks_snapshot(self) -> None:
        db = SessionLocal()
        try:
            tasks = task_service.list_tasks(db)
            data = [task_service.to_task_out(task).model_dump(by_alias=True, mode="json") for task in tasks]
        finally:
            db.close()
        await self.broadcast({"type": "tasks_snapshot", "tasks": data})

    def publish_tasks_snapshot_sync(self) -> None:
        if not self._clients or self._loop is None:
            return
        asyncio.run_coroutine_threadsafe(self.publish_tasks_snapshot(), self._loop)


task_ws_manager = TaskWsManager()

