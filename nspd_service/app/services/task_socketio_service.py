from __future__ import annotations

import asyncio
import secrets
from typing import Any

import socketio

from app.deps.api_key import verify_realtime_token
from app.core.config import get_cors_allow_origins, settings
from app.db.session import SessionLocal
import app.services.task_service as task_service

sio = socketio.AsyncServer(async_mode="asgi", cors_allowed_origins=get_cors_allow_origins())
_loop: asyncio.AbstractEventLoop | None = None


@sio.event
async def connect(sid: str, _environ: dict, auth: dict | None) -> bool:
    global _loop
    token = (auth or {}).get("token")
    api_key = (auth or {}).get("apiKey") or (auth or {}).get("api_key")

    if api_key and secrets.compare_digest(str(api_key), settings.service_api_key):
        _loop = asyncio.get_running_loop()
        await publish_tasks_snapshot()
        return True

    if not verify_realtime_token(token):
        return False
    _loop = asyncio.get_running_loop()
    await publish_tasks_snapshot()
    return True


@sio.event
async def disconnect(_sid: str) -> None:
    return None


async def publish_tasks_snapshot() -> None:
    db = SessionLocal()
    try:
        tasks = task_service.list_tasks(db)
        data = [task_service.to_task_out(task).model_dump(by_alias=True, mode="json") for task in tasks]
    finally:
        db.close()
    await sio.emit("tasks_snapshot", {"tasks": data})


def publish_tasks_snapshot_sync() -> None:
    if _loop is None:
        return
    asyncio.run_coroutine_threadsafe(publish_tasks_snapshot(), _loop)


def socketio_mount_app(_other_asgi_app: Any = None):
    return socketio.ASGIApp(sio, other_asgi_app=_other_asgi_app, socketio_path="ws/socket.io")

