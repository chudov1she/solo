from __future__ import annotations

import threading
import time
from pathlib import Path

from openpyxl import Workbook

from app.core import runtime as runtime_settings
from app.db.session import SessionLocal
from app.models.task import Task, TaskError
from app.services.task_runtime_pipeline import execute_task_pipeline
from app.services.task_socketio_service import publish_tasks_snapshot_sync
from app.services.task_service import (
    TASK_STORAGE_ROOT,
    advance_task_stage,
    append_log,
    get_task,
)

_lock = threading.Lock()
_running_workers: dict[str, threading.Thread] = {}

_stage_log_message = {
    "parsing": ("parser-worker", "Подготовка и валидация входных данных"),
    "api_lookup": ("rosreestr-api", "Запросы в API Росреестра запущены"),
    "map_generation": ("map-renderer", "Генерация карт и пространственных слоев"),
    "excel_build": ("excel-exporter", "Сборка Excel-отчета"),
    "done": ("storage", "Пайплайн завершен успешно"),
}


def _build_result_preview(task: Task, partial: bool) -> dict:
    rows: list[list[str]] = [["Кадастровый номер", "Статус", "Комментарий"]]
    success_count = max(task.successful_count, 1 if partial else len(task.cadastral_numbers))
    for number in task.cadastral_numbers[:success_count]:
        rows.append([number, "OK", "Обработано"])
    return {"sheets": [{"name": "Частичный результат" if partial else "Результат", "rows": rows}]}


def _ensure_result_file(task: Task, file_name: str, partial: bool) -> str:
    result_dir = Path(TASK_STORAGE_ROOT) / task.id / "result"
    result_dir.mkdir(parents=True, exist_ok=True)
    file_path = result_dir / file_name
    if not file_path.exists() or file_path.stat().st_size == 0:
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Частичный результат" if partial else "Результат"
        sheet.append(["Кадастровый номер", "Статус", "Комментарий"])
        total_numbers = task.cadastral_numbers or []
        success_count = max(task.successful_count, 1 if partial else len(total_numbers))
        success_rows = total_numbers[:success_count]
        for number in success_rows:
            sheet.append([number, "OK", "Обработано"])
        if partial and total_numbers:
            failed_number = total_numbers[-1]
            if failed_number not in success_rows:
                sheet.append([failed_number, "ERROR", "Ошибка построения карты"])
        workbook.save(file_path)
    return f"/storage/tasks/{task.id}/result/{file_name}"


def _run(task_id: str) -> None:
    try:
        if runtime_settings.task_execution_mode().lower() == "real":
            db = SessionLocal()
            try:
                execute_task_pipeline(db, task_id, on_progress=publish_tasks_snapshot_sync)
            finally:
                db.close()
            publish_tasks_snapshot_sync()
            return

        while True:
            db = SessionLocal()
            try:
                task = get_task(db, task_id)
                if not task:
                    return
                if task.stage in {"done", "error", "stopped"}:
                    return

                advance_task_stage(db, task)
                service, message = _stage_log_message.get(task.stage, ("pipeline", f"Этап: {task.stage}"))
                append_log(db, task, level="info", message=f"[{service}] {message}", stage=task.stage)

                # Deterministic failure case for UI testing.
                should_fail = task.stage == "map_generation" and task.id.endswith("3")
                if should_fail:
                    failed_number = task.cadastral_numbers[-1] if task.cadastral_numbers else "unknown"
                    task.status = "failed"
                    task.stage = "error"
                    task.failed_count = 1
                    task.successful_count = max(task.processed_count - 1, 0)
                    task.has_partial_result = True
                    task.report_name = f"partial_report_{task.id}.xlsx"
                    task.result_file_url = _ensure_result_file(task, task.report_name, partial=True)
                    task.result_preview = _build_result_preview(task, partial=True)
                    db.add(TaskError(task_id=task.id, cadastral_number=failed_number, message="Не удалось построить карту"))
                    append_log(
                        db,
                        task,
                        level="error",
                        message="[map-renderer] Критическая ошибка построения карты",
                        stage="error",
                        cadastral_number=failed_number,
                    )
                    db.add(task)
                    db.commit()
                    return

                if task.stage == "done":
                    task.progress = 100
                    task.processed_count = len(task.cadastral_numbers)
                    task.successful_count = max(task.processed_count - task.failed_count, 0)
                    task.report_name = task.report_name or f"report_{task.id}.xlsx"
                    task.result_file_url = task.result_file_url or _ensure_result_file(task, task.report_name, partial=False)
                    task.result_preview = task.result_preview or _build_result_preview(task, partial=False)
                    db.add(task)
                db.commit()
                publish_tasks_snapshot_sync()
            finally:
                db.close()
            time.sleep(1.2)
    finally:
        with _lock:
            _running_workers.pop(task_id, None)


def ensure_worker(task_id: str) -> None:
    with _lock:
        thread = _running_workers.get(task_id)
        if thread and thread.is_alive():
            return
        new_thread = threading.Thread(target=_run, args=(task_id,), daemon=True)
        _running_workers[task_id] = new_thread
        new_thread.start()

