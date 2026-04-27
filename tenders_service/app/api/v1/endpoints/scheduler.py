from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.deps.api_key import require_api_key
from app.models.scheduler import SchedulerJob
from app.schemas.scheduler import SchedulerJobCreate, SchedulerJobOut, SchedulerJobPatch
from app.services import scheduler_service as sched_svc

router = APIRouter(prefix="/scheduler", tags=["Планировщик"], dependencies=[Depends(require_api_key)])


def _iso_utc(dt) -> str | None:
    if not dt:
        return None
    from datetime import timezone
    aware = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    return aware.astimezone(timezone.utc).isoformat()


def _job_to_out(job: SchedulerJob, scheduler_service=None) -> SchedulerJobOut:
    cfg: dict[str, Any] = {}
    if job.config_json:
        try:
            cfg = json.loads(job.config_json)
        except Exception:
            cfg = {}
    
    # Получить актуальное next_run_at из APScheduler, если доступен
    next_run_at_iso = _iso_utc(job.next_run_at) if job.next_run_at else None
    # Для активных задач приоритет у "живого" next_run_time из APScheduler.
    if scheduler_service and job.enabled:
        ap_job = scheduler_service.scheduler.get_job(f"tenders_job_{job.id}")
        if ap_job and ap_job.next_run_time:
            from datetime import timezone

            nr = ap_job.next_run_time
            next_run_dt = nr.astimezone(timezone.utc) if nr.tzinfo else nr.replace(tzinfo=timezone.utc)
            next_run_at_iso = next_run_dt.isoformat()
    
    return SchedulerJobOut(
        id=job.id,
        name=job.name,
        trigger_type=job.trigger_type,  # type: ignore[arg-type]
        cron_expr=job.cron_expr,
        interval_seconds=job.interval_seconds,
        timezone=job.timezone,
        enabled=job.enabled,
        config=cfg,
        last_run_at=_iso_utc(job.last_run_at),
        next_run_at=next_run_at_iso,
        created_at=_iso_utc(job.created_at),
        updated_at=_iso_utc(job.updated_at),
    )


def _get_scheduler(request: Request):
    return request.app.state.scheduler_service


@router.get("/jobs", response_model=list[SchedulerJobOut], summary="Задания планировщика")
def list_jobs(request: Request, db: Session = Depends(get_db)) -> list[SchedulerJobOut]:
    scheduler_service = _get_scheduler(request)
    return [_job_to_out(j, scheduler_service) for j in sched_svc.list_jobs(db)]


@router.post("/jobs", response_model=SchedulerJobOut, summary="Создать задание")
def create_job(
    body: SchedulerJobCreate,
    request: Request,
    db: Session = Depends(get_db),
) -> SchedulerJobOut:
    j = sched_svc.create_job(
        db,
        name=body.name,
        trigger_type=body.trigger_type,
        cron_expr=body.cron_expr,
        interval_seconds=body.interval_seconds,
        timezone=body.timezone,
        enabled=body.enabled,
        config=body.config,
    )
    scheduler_service = _get_scheduler(request)
    scheduler_service.sync_jobs_from_db(db)
    db.refresh(j)  # Обновить объект после sync
    return _job_to_out(j, scheduler_service)


@router.get("/jobs/{job_id}", response_model=SchedulerJobOut, summary="Задание по id")
def get_job(job_id: int, request: Request, db: Session = Depends(get_db)) -> SchedulerJobOut:
    j = sched_svc.get_job(db, job_id)
    if not j:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    scheduler_service = _get_scheduler(request)
    return _job_to_out(j, scheduler_service)


@router.patch("/jobs/{job_id}", response_model=SchedulerJobOut, summary="Обновить задание")
def patch_job(
    job_id: int,
    body: SchedulerJobPatch,
    request: Request,
    db: Session = Depends(get_db),
) -> SchedulerJobOut:
    j = sched_svc.get_job(db, job_id)
    if not j:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    data = body.model_dump(exclude_unset=True)
    if "name" in data and data["name"] is not None:
        j.name = data["name"]
    if "trigger_type" in data and data["trigger_type"] is not None:
        j.trigger_type = data["trigger_type"]
    if "cron_expr" in data:
        j.cron_expr = data["cron_expr"]
    if "interval_seconds" in data:
        j.interval_seconds = data["interval_seconds"]
    if "timezone" in data and data["timezone"] is not None:
        j.timezone = data["timezone"]
    if "enabled" in data and data["enabled"] is not None:
        j.enabled = data["enabled"]
    if "config" in data and data["config"] is not None:
        j.config_json = json.dumps(data["config"], ensure_ascii=False)
    db.commit()
    db.refresh(j)
    scheduler_service = _get_scheduler(request)
    scheduler_service.sync_jobs_from_db(db)
    db.refresh(j)  # Обновить после sync
    return _job_to_out(j, scheduler_service)


@router.delete("/jobs/{job_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Удалить задание")
def delete_job(job_id: int, request: Request, db: Session = Depends(get_db)) -> None:
    j = sched_svc.get_job(db, job_id)
    if not j:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    sched_svc.delete_job(db, j)
    _get_scheduler(request).sync_jobs_from_db(db)


@router.post("/jobs/{job_id}/trigger", summary="Запустить задание вручную")
async def trigger_job(job_id: int, request: Request, db: Session = Depends(get_db)) -> dict:
    j = sched_svc.get_job(db, job_id)
    if not j:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    svc = _get_scheduler(request)
    return await svc.trigger_job(job_id)
