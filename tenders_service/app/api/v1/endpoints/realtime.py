"""Состояние прогона парсинга: REST (polling) и WebSocket."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect

from app.deps.api_key import require_api_key, validate_api_key
from app.services.parse_state_hub import build_parse_state_sync, hub

router = APIRouter(prefix="/realtime", tags=["Realtime"])


@router.get("/parse-state", summary="Текущее состояние парсинга (для polling)")
def get_parse_state(_: None = Depends(require_api_key)) -> dict:
    return build_parse_state_sync()


@router.websocket("/parse-state/ws")
async def websocket_parse_state(
    websocket: WebSocket,
    api_key: str | None = Query(None, description="Тот же ключ, что X-API-Key (браузер не шлёт заголовки в WS)"),
) -> None:
    await websocket.accept()
    if not validate_api_key(api_key):
        await websocket.close(code=1008)
        return
    await hub.register(websocket)
    try:
        await websocket.send_text(json.dumps(build_parse_state_sync(), ensure_ascii=False, default=str))
        while True:
            try:
                await websocket.receive_text()
            except WebSocketDisconnect:
                break
    finally:
        await hub.unregister(websocket)
