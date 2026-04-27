from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING, Any

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models.scheduler import SchedulerJob, SchedulerJobExecution

if TYPE_CHECKING:
    from app.services.parse_coordinator import ParseCoordinator

logger = logging.getLogger(__name__)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class SchedulerService:
    def __init__(self, coordinator: ParseCoordinator) -> None:
        self.coordinator = coordinator
        self.scheduler = AsyncIOScheduler(timezone="Europe/Moscow")
        self._started = False
        # Если сервис был недоступен в момент cron-времени, допускаем "догон" запуска.
        # 6 часов достаточно для типичного утреннего слота и не приводит к слишком поздним запускам.
        self._misfire_grace_seconds = 6 * 60 * 60

    async def start(self) -> None:
        if self._started:
            return
        self.scheduler.start()
        self._started = True
        db = SessionLocal()
        try:
            for job in db.query(SchedulerJob).filter(SchedulerJob.enabled.is_(True)).all():
                self._register_job(job)
                self._update_next_run_at(db, job.id)
                self._schedule_startup_catchup_if_needed(job)
        finally:
            db.close()

    async def shutdown(self) -> None:
        if self._started:
            self.scheduler.shutdown(wait=False)
            self._started = False

    def _register_job(self, job: SchedulerJob) -> None:
        sid = f"tenders_job_{job.id}"
        if job.trigger_type == "interval":
            sec = max(int(job.interval_seconds or 3600), 10)
            trigger: IntervalTrigger | CronTrigger = IntervalTrigger(seconds=sec)
        else:
            expr = (job.cron_expr or "30 8 * * 1-5").split()
            if len(expr) != 5:
                expr = ["30", "8", "*", "*", "1-5"]
            trigger = CronTrigger(
                minute=expr[0],
                hour=expr[1],
                day=expr[2],
                month=expr[3],
                day_of_week=expr[4],
                timezone=job.timezone or "Europe/Moscow",
            )
        self.scheduler.add_job(
            self._run_db_job,
            trigger=trigger,
            id=sid,
            replace_existing=True,
            kwargs={"job_id": job.id},
            name=job.name,
            max_instances=1,
            coalesce=True,
            misfire_grace_time=self._misfire_grace_seconds,
        )

    def sync_jobs_from_db(self, db: Session) -> None:
        """После CRUD пересобрать задания APScheduler."""
        if not self._started:
            return
        for sid in list(self.scheduler.get_jobs()):
            if sid.id and str(sid.id).startswith("tenders_job_"):
                self.scheduler.remove_job(sid.id)
        for job in db.query(SchedulerJob).filter(SchedulerJob.enabled.is_(True)).all():
            self._register_job(job)
            # Обновить next_run_at сразу после регистрации
            self._update_next_run_at(db, job.id)

    def _update_next_run_at(self, db: Session, job_id: int) -> None:
        """Обновить next_run_at из APScheduler."""
        job = db.get(SchedulerJob, job_id)
        if not job or not job.enabled:
            return
        ap_job = self.scheduler.get_job(f"tenders_job_{job_id}")
        if ap_job and ap_job.next_run_time:
            nr = ap_job.next_run_time
            job.next_run_at = (
                nr.astimezone(timezone.utc) if nr.tzinfo else nr.replace(tzinfo=timezone.utc)
            )
            db.commit()

    def _schedule_startup_catchup_if_needed(self, job: SchedulerJob) -> None:
        """Если сервис поднялся после планового времени и за сегодня запуска не было — выполнить один catch-up."""
        if not job.enabled or job.trigger_type != "cron" or not job.cron_expr:
            return
        try:
            expr = job.cron_expr.split()
            if len(expr) != 5:
                return
            minute = int(expr[0])
            hour = int(expr[1])
            days_raw = expr[4]
            if days_raw == "*":
                days = {0, 1, 2, 3, 4, 5, 6}
            else:
                days = {int(x) for x in days_raw.split(",") if x.strip().isdigit()}

            from zoneinfo import ZoneInfo

            tz = ZoneInfo(job.timezone or "Europe/Moscow")
            now_local = datetime.now(tz)
            if now_local.weekday() not in days:
                return

            planned_today = now_local.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if now_local < planned_today:
                return

            if job.last_run_at:
                last = job.last_run_at
                if last.tzinfo is None:
                    last = last.replace(tzinfo=timezone.utc)
                if last.astimezone(tz) >= planned_today:
                    return

            # Запускаем один раз с минимальной задержкой, чтобы не блокировать startup.
            self.scheduler.add_job(
                self._run_db_job,
                trigger="date",
                run_date=datetime.now(timezone.utc) + timedelta(seconds=2),
                kwargs={"job_id": job.id},
                id=f"tenders_job_catchup_{job.id}",
                replace_existing=True,
                name=f"{job.name} (catch-up)",
                max_instances=1,
            )
            logger.info("scheduler catch-up queued for job_id=%s", job.id)
        except Exception:
            logger.exception("failed to schedule startup catch-up for job_id=%s", job.id)

    async def _run_db_job(self, job_id: int) -> dict[str, Any]:
        db = SessionLocal()
        ex = SchedulerJobExecution(job_id=job_id, status="started", started_at=utcnow())
        db.add(ex)
        db.commit()
        db.refresh(ex)
        exec_id = ex.id
        db.close()
        try:
            out = await self.coordinator.trigger(trigger_type="scheduler", wait=True)
            result = out.get("result") if isinstance(out.get("result"), dict) else {}
            run_id = result.get("run_id") if isinstance(result, dict) else None
            if run_id is None:
                run_id = out.get("run_id")
            db = SessionLocal()
            try:
                e = db.get(SchedulerJobExecution, exec_id)
                if e:
                    e.status = "success" if result.get("ok", True) else "failed"
                    e.finished_at = utcnow()
                    e.run_id = run_id if isinstance(run_id, int) else None
                    if not result.get("ok"):
                        e.error_text = str(result.get("error", ""))
                job = db.get(SchedulerJob, job_id)
                if job:
                    job.last_run_at = utcnow()
                    ap_job = self.scheduler.get_job(f"tenders_job_{job_id}")
                    if ap_job and ap_job.next_run_time:
                        nr = ap_job.next_run_time
                        job.next_run_at = (
                            nr.astimezone(timezone.utc) if nr.tzinfo else nr.replace(tzinfo=timezone.utc)
                        )
                db.commit()
            finally:
                db.close()
            return out
        except Exception as exc:
            logger.exception("scheduler job %s", job_id)
            db = SessionLocal()
            try:
                e = db.get(SchedulerJobExecution, exec_id)
                if e:
                    e.status = "failed"
                    e.finished_at = utcnow()
                    e.error_text = str(exc)
                    db.commit()
            finally:
                db.close()
            raise

    async def trigger_job(self, job_id: int) -> dict[str, Any]:
        return await self._run_db_job(job_id)

    def status(self) -> dict[str, Any]:
        return {"started": self._started, "active_run_id": self.coordinator.get_active_run_id()}


def list_jobs(db: Session) -> list[SchedulerJob]:
    return db.query(SchedulerJob).order_by(SchedulerJob.id).all()


def get_job(db: Session, job_id: int) -> SchedulerJob | None:
    return db.get(SchedulerJob, job_id)


def create_job(
    db: Session,
    *,
    name: str,
    trigger_type: str,
    cron_expr: str | None,
    interval_seconds: int | None,
    timezone: str,
    enabled: bool,
    config: dict[str, Any] | None,
) -> SchedulerJob:
    j = SchedulerJob(
        name=name,
        trigger_type=trigger_type,
        cron_expr=cron_expr,
        interval_seconds=interval_seconds,
        timezone=timezone,
        enabled=enabled,
        config_json=json.dumps(config or {}, ensure_ascii=False),
    )
    db.add(j)
    db.commit()
    db.refresh(j)
    return j


def patch_job(db: Session, job: SchedulerJob, **fields: Any) -> SchedulerJob:
    for k, v in fields.items():
        if v is None and k == "config_json":
            continue
        if hasattr(job, k) and v is not None:
            setattr(job, k, v)
    db.commit()
    db.refresh(job)
    return job


def delete_job(db: Session, job: SchedulerJob) -> None:
    db.delete(job)
    db.commit()
