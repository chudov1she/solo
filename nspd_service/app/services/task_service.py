from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
import shutil
from typing import Iterable
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import UploadFile
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, selectinload

from app.models.task import Task, TaskError, TaskLog, TaskSourceFile
from app.schemas.task import TaskOut
from app.services.object_storage import ObjectStorageService, guess_content_type

TASK_STORAGE_ROOT = Path("storage/tasks")

NEXT_STAGE: dict[str, str] = {
    "queued": "parsing",
    "parsing": "api_lookup",
    "api_lookup": "map_generation",
    "map_generation": "excel_build",
    "excel_build": "done",
    "done": "done",
    "error": "error",
    "stopped": "stopped",
}
STATUS_BY_STAGE: dict[str, str] = {
    "queued": "pending",
    "parsing": "processing",
    "api_lookup": "processing",
    "map_generation": "processing",
    "excel_build": "processing",
    "done": "completed",
    "error": "failed",
    "stopped": "stopped",
}
ORDERED_STAGES = ["queued", "parsing", "api_lookup", "map_generation", "excel_build", "done"]
try:
    MSK_TZ = ZoneInfo("Europe/Moscow")
except ZoneInfoNotFoundError:
    MSK_TZ = timezone(timedelta(hours=3), name="MSK")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _task_dir(task_id: str) -> Path:
    return TASK_STORAGE_ROOT / task_id


def _sanitize_file_name(file_name: str) -> str:
    cleaned = re.sub(r"[^\w.\- ]", "_", file_name.strip(), flags=re.UNICODE)
    cleaned = re.sub(r"\s+", "_", cleaned, flags=re.UNICODE)
    cleaned = cleaned.strip("._")
    return cleaned or f"file_{uuid4().hex[:8]}.bin"


def _next_task_id(db: Session) -> str:
    rows = db.scalars(select(Task.id)).all()
    max_num = 0
    for value in rows:
        match = re.match(r"T-(\d+)$", value or "")
        if match:
            max_num = max(max_num, int(match.group(1)))
    return f"T-{max_num + 1}"


def _progress_for_stage(stage: str) -> int:
    if stage not in ORDERED_STAGES:
        return 0
    idx = ORDERED_STAGES.index(stage)
    return round((idx / (len(ORDERED_STAGES) - 1)) * 100)


def _format_msk(dt: datetime) -> str:
    normalized = dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    return normalized.astimezone(MSK_TZ).strftime("%d.%m.%Y, %H:%M:%S")


def _build_task_title(task_id: str) -> str:
    match = re.match(r"T-(\d+)$", task_id)
    number = match.group(1) if match else task_id
    return f"Задача №{number}"


def append_log(
    db: Session,
    task: Task,
    *,
    level: str,
    message: str,
    stage: str | None = None,
    cadastral_number: str | None = None,
    at: datetime | None = None,
) -> TaskLog:
    entry = TaskLog(
        task_id=task.id,
        at=at or _utcnow(),
        level=level,
        message=message,
        stage=stage,
        cadastral_number=cadastral_number,
    )
    db.add(entry)
    return entry


def to_task_out(task: Task) -> TaskOut:
    source_files = task.source_files or []
    source_file_names = [item.file_name for item in source_files] or None
    source_file_urls = [item.file_url for item in source_files] or None

    return TaskOut(
        id=task.id,
        source=task.source,
        sourceText=task.source_text,
        sourceFileName=task.source_file_name,
        sourceFileUrl=task.source_file_url,
        sourceFileNames=source_file_names,
        sourceFileUrls=source_file_urls,
        status=task.status,
        stage=task.stage,
        title=task.title,
        createdBy=task.created_by,
        createdAt=_format_msk(task.created_at),
        updatedAt=_format_msk(task.updated_at),
        cadastralNumbers=task.cadastral_numbers,
        processedCount=task.processed_count,
        successfulCount=task.successful_count,
        failedCount=task.failed_count,
        progress=task.progress,
        reportName=task.report_name,
        resultFileUrl=task.result_file_url,
        hasPartialResult=task.has_partial_result,
        resultPreview=task.result_preview,
        errors=[{"cadastralNumber": e.cadastral_number, "message": e.message} for e in (task.errors or [])],
        logs=[
            {
                "at": _format_msk(log.at),
                "level": log.level,
                "message": log.message,
                "stage": log.stage,
                "cadastralNumber": log.cadastral_number,
            }
            for log in (task.logs or [])
        ],
    )


def get_task(db: Session, task_id: str) -> Task | None:
    stmt = (
        select(Task)
        .where(Task.id == task_id)
        .options(selectinload(Task.source_files), selectinload(Task.errors), selectinload(Task.logs))
    )
    return db.scalar(stmt)


def list_tasks(db: Session) -> list[Task]:
    stmt = (
        select(Task)
        .order_by(desc(Task.created_at))
        .options(selectinload(Task.source_files), selectinload(Task.errors), selectinload(Task.logs))
    )
    return list(db.scalars(stmt).all())


def create_task(
    db: Session,
    *,
    source: str,
    cadastral_numbers: list[str],
    created_by: str | None,
    source_text: str | None = None,
    files: Iterable[UploadFile] | None = None,
) -> Task:
    now = _utcnow()
    task_id = _next_task_id(db)
    task = Task(
        id=task_id,
        source=source,
        source_text=source_text if source == "text" else None,
        status="pending",
        stage="queued",
        title=_build_task_title(task_id),
        created_by=created_by,
        created_at=now,
        updated_at=now,
        cadastral_numbers=cadastral_numbers,
        processed_count=0,
        successful_count=0,
        failed_count=0,
        progress=0,
    )
    db.add(task)
    db.flush()

    task_dir = _task_dir(task.id)
    sources_dir = task_dir / "sources"
    sources_dir.mkdir(parents=True, exist_ok=True)
    storage = ObjectStorageService()

    if source == "text":
        source_name = f"{task.id}_input.txt"
        source_path = sources_dir / source_name
        source_path.write_text(source_text or "", encoding="utf-8")
        source_url = f"/storage/tasks/{task.id}/sources/{source_name}"
        object_key: str | None = None
        if storage.is_configured():
            source_key = f"tasks/{task.id}/sources/{source_name}"
            source_url = storage.upload_file(source_path, source_key, guess_content_type(source_path))
            object_key = source_key
            source_path.unlink(missing_ok=True)
        task.source_file_name = source_name
        task.source_file_url = source_url
        db.add(
            TaskSourceFile(
                task_id=task.id,
                order_index=0,
                file_name=source_name,
                file_url=source_url,
                object_key=object_key,
            )
        )

    if source == "file" and files:
        for idx, file in enumerate(files):
            name = _sanitize_file_name(file.filename or f"source_{idx + 1}.bin")
            target_path = sources_dir / name
            with target_path.open("wb") as destination:
                shutil.copyfileobj(file.file, destination)
            url = f"/storage/tasks/{task.id}/sources/{name}"
            object_key: str | None = None
            if storage.is_configured():
                source_key = f"tasks/{task.id}/sources/{name}"
                url = storage.upload_file(target_path, source_key, guess_content_type(target_path))
                object_key = source_key
                target_path.unlink(missing_ok=True)
            db.add(
                TaskSourceFile(
                    task_id=task.id,
                    order_index=idx,
                    file_name=name,
                    file_url=url,
                    object_key=object_key,
                )
            )
            if idx == 0:
                task.source_file_name = name
                task.source_file_url = url

    append_log(
        db,
        task,
        level="info",
        message="[scheduler] Задача зарегистрирована и поставлена в очередь",
        stage="queued",
        at=now,
    )
    db.commit()
    db.refresh(task)
    return get_task(db, task.id) or task


def stop_task(db: Session, task: Task) -> Task:
    now = _utcnow()
    task.status = "stopped"
    task.stage = "stopped"
    task.updated_at = now
    append_log(db, task, level="warning", message="[scheduler] Задача остановлена оператором", stage="stopped", at=now)
    db.add(task)
    db.commit()
    return get_task(db, task.id) or task


def run_task(db: Session, task: Task) -> Task:
    now = _utcnow()
    if task.stage == "stopped":
        task.stage = "queued"
        task.status = "pending"
        task.progress = max(task.progress, _progress_for_stage("queued"))
        append_log(db, task, level="info", message="[scheduler] Задача возобновлена", stage="queued", at=now)
    task.updated_at = now
    db.add(task)
    db.commit()
    return get_task(db, task.id) or task


def delete_task(db: Session, task: Task) -> None:
    storage = ObjectStorageService()
    task_id = task.id
    db.delete(task)
    db.commit()
    if storage.is_configured():
        try:
            storage.delete_prefix(f"tasks/{task_id}/")
        except Exception:
            pass
    task_dir = _task_dir(task_id)
    if task_dir.exists():
        shutil.rmtree(task_dir, ignore_errors=True)


def repeat_task(db: Session, source_task: Task) -> Task:
    now = _utcnow()

    source_task.status = "pending"
    source_task.stage = "queued"
    source_task.progress = 0
    source_task.processed_count = 0
    source_task.successful_count = 0
    source_task.failed_count = 0
    source_task.report_name = None
    source_task.result_file_url = None
    source_task.has_partial_result = None
    source_task.result_preview = None
    source_task.updated_at = now

    # Clear previous run artifacts/logs/errors and keep the same task id/source.
    db.query(TaskError).filter(TaskError.task_id == source_task.id).delete(synchronize_session=False)
    db.query(TaskLog).filter(TaskLog.task_id == source_task.id).delete(synchronize_session=False)

    result_dir = _task_dir(source_task.id) / "result"
    if result_dir.exists():
        shutil.rmtree(result_dir, ignore_errors=True)

    append_log(
        db,
        source_task,
        level="info",
        message="[scheduler] Задача перезапущена оператором",
        stage="queued",
        at=now,
    )
    db.add(source_task)
    db.commit()
    db.refresh(source_task)
    return get_task(db, source_task.id) or source_task


def advance_task_stage(db: Session, task: Task) -> Task:
    if task.stage in {"done", "error", "stopped"}:
        return task
    next_stage = NEXT_STAGE.get(task.stage, "done")
    task.stage = next_stage
    task.status = STATUS_BY_STAGE[next_stage]
    task.progress = max(task.progress, _progress_for_stage(next_stage))
    total = len(task.cadastral_numbers)
    if total > 0:
        task.processed_count = min(total, task.processed_count + 1)
        task.successful_count = max(0, task.processed_count - task.failed_count)
    task.updated_at = _utcnow()
    db.add(task)
    return task

