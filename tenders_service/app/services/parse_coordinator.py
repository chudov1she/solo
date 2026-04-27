"""Один активный прогон; повторный запрос присоединяется к текущему."""

from __future__ import annotations

import asyncio
from typing import Any

from app.db.session import SessionLocal
from app.services import parse_run_service
from app.services.parse_executor import execute_parse_run_sync


class ParseCoordinator:
    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._task: asyncio.Task | None = None
        self._current_run_id: int | None = None

    def get_active_run_id(self) -> int | None:
        if self._task and not self._task.done():
            return self._current_run_id
        return None

    async def trigger(self, *, trigger_type: str = "api", wait: bool = False, task_id: int | None = None) -> dict[str, Any]:
        wait_task: asyncio.Task | None = None
        joined = False
        run_id_out: int | None = None

        async with self._lock:
            if self._task and not self._task.done() and self._current_run_id is not None:
                joined = True
                run_id_out = self._current_run_id
                db = SessionLocal()
                try:
                    parse_run_service.increment_joined(db, run_id_out)
                finally:
                    db.close()
                if wait:
                    wait_task = self._task
                else:
                    return {"joined": True, "run_id": run_id_out, "status": "running"}

            if not joined:
                db = SessionLocal()
                try:
                    run = parse_run_service.create_run(db, trigger_type, task_id=task_id)
                    new_id = run.id
                finally:
                    db.close()
                run_id_out = new_id

                task = asyncio.create_task(self._execute(new_id, trigger_type))

                def _cleanup(_: asyncio.Task) -> None:
                    self._task = None
                    self._current_run_id = None

                self._task = task
                self._current_run_id = new_id
                task.add_done_callback(_cleanup)

                if wait:
                    wait_task = task
                else:
                    return {"joined": False, "run_id": new_id, "status": "queued"}

        assert wait_task is not None
        result = await wait_task
        return {
            "joined": joined,
            "run_id": run_id_out,
            "result": result,
        }

    async def _execute(self, run_id: int, trigger_type: str) -> dict[str, Any]:
        return await asyncio.to_thread(execute_parse_run_sync, run_id, trigger_type)


coordinator = ParseCoordinator()
