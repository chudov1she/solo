"""Трансляция состояния активного прогона: WebSocket-подписчики + фоновый pump."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger(__name__)

# Устанавливается в hub.start() — основной loop uvicorn для broadcast из worker-thread.
_main_loop: asyncio.AbstractEventLoop | None = None


def build_parse_state_sync() -> dict[str, Any]:
    """Снимок для GET /realtime/parse-state и WS (вызов из thread или напрямую)."""
    from app.db.session import SessionLocal
    from app.models.parse_run import ParseRun
    from app.services.parse_coordinator import coordinator

    run_id = coordinator.get_active_run_id()
    out: dict[str, Any] = {
        "type": "parse_state",
        "active_run_id": run_id,
        "parsing": run_id is not None,
        "run": None,
    }
    if run_id:
        db = SessionLocal()
        try:
            r = db.get(ParseRun, run_id)
            if r:
                out["run"] = {
                    "id": r.id,
                    "status": r.status,
                    "trigger_type": r.trigger_type,
                    "total_found": r.total_found,
                    "total_filtered": r.total_filtered,
                    "started_at": r.started_at.isoformat() if r.started_at else None,
                    "finished_at": r.finished_at.isoformat() if r.finished_at else None,
                    "error_text": r.error_text,
                }
        finally:
            db.close()
    return out


async def broadcast_log_event(run_id: int, level: str, message: str, stage: str | None = None, platform_code: str | None = None) -> None:
    """Отправить log-событие по WebSocket всем подключенным клиентам."""
    payload = {
        "type": "parse_log",
        "run_id": run_id,
        "level": level,
        "message": message,
        "stage": stage,
        "platform_code": platform_code,
    }
    await hub._broadcast(payload)


class ParseStateHub:
    def __init__(self) -> None:
        self._clients: set[WebSocket] = set()
        self._lock = asyncio.Lock()
        self._pump_task: asyncio.Task[Any] | None = None

    async def start(self) -> None:
        global _main_loop
        _main_loop = asyncio.get_running_loop()
        if self._pump_task and not self._pump_task.done():
            return
        self._pump_task = asyncio.create_task(self._pump_loop(), name="parse_state_pump")

    async def shutdown(self) -> None:
        global _main_loop
        _main_loop = None
        if self._pump_task:
            self._pump_task.cancel()
            try:
                await self._pump_task
            except asyncio.CancelledError:
                pass
            self._pump_task = None
        async with self._lock:
            for ws in list(self._clients):
                try:
                    await ws.close()
                except Exception:
                    pass
            self._clients.clear()

    async def register(self, ws: WebSocket) -> None:
        async with self._lock:
            self._clients.add(ws)

    async def unregister(self, ws: WebSocket) -> None:
        async with self._lock:
            self._clients.discard(ws)

    async def _broadcast(self, payload: dict[str, Any]) -> None:
        text = json.dumps(payload, ensure_ascii=False, default=str)
        async with self._lock:
            clients = list(self._clients)
        dead: list[WebSocket] = []
        for ws in clients:
            try:
                await ws.send_text(text)
            except Exception:
                dead.append(ws)
        for ws in dead:
            await self.unregister(ws)

    async def _pump_loop(self) -> None:
        while True:
            try:
                await asyncio.sleep(2.5)
                async with self._lock:
                    if not self._clients:
                        continue
                body = await asyncio.to_thread(build_parse_state_sync)
                await self._broadcast(body)
            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("parse-state pump tick")


hub = ParseStateHub()


def publish_parse_event_from_thread(payload: dict[str, Any]) -> None:
    """Безопасная отправка события в WebSocket из sync-кода (thread pool парсера)."""
    loop = _main_loop
    if loop is None or not loop.is_running():
        return
    try:
        fut = asyncio.run_coroutine_threadsafe(hub._broadcast(payload), loop)

        def _log_err(f: asyncio.Future) -> None:
            try:
                f.result()
            except Exception:
                logger.debug("broadcast from thread failed", exc_info=True)

        fut.add_done_callback(_log_err)
    except Exception:
        logger.debug("publish_parse_event_from_thread failed", exc_info=True)
