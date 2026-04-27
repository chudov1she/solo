from __future__ import annotations

from pathlib import Path
from typing import Callable

from sqlalchemy.orm import Session

from app.core import runtime as runtime_settings
from app.models.task import Task, TaskError
from app.services.task_runtime_api_service import RuntimeAPIClient
from app.services.task_runtime_excel_service import build_excel_report, build_result_preview
from app.services.task_runtime_map_service import RuntimeMapService
from app.services.task_runtime_types import RealEstateObject
from app.services.object_storage import ObjectStorageService, guess_content_type
from app.services import system_state_service
from app.services.task_service import TASK_STORAGE_ROOT, append_log, get_task
from app.services.task_service import _utcnow


def execute_task_pipeline(db: Session, task_id: str, on_progress: Callable[[], None] | None = None) -> None:
    task = get_task(db, task_id)
    if not task or task.stage in {"done", "error", "stopped"}:
        return

    cadastral_numbers = task.cadastral_numbers or []
    if not cadastral_numbers:
        _fail_task(db, task, "В задаче отсутствуют кадастровые номера", on_progress)
        return

    append_log(
        db,
        task,
        level="info",
        message=f"[pipeline] Старт обработки: объектов={len(cadastral_numbers)}",
        stage="queued",
    )
    db.commit()
    _emit_progress(on_progress)

    _set_stage(db, task, "parsing", "parser-worker", "Подготовка и валидация входных данных")
    db.commit()
    _emit_progress(on_progress)

    api_client = RuntimeAPIClient()
    if not api_client.is_configured():
        _fail_task(db, task, "API Росреестра не сконфигурирован", on_progress)
        return
    if not api_client.check_availability():
        _fail_task(db, task, "API Росреестра временно недоступен", on_progress)
        return

    _set_stage(db, task, "api_lookup", "rosreestr-api", "Запросы в API Росреестра запущены")
    db.commit()
    _emit_progress(on_progress)
    progress_start = _progress("api_lookup")
    progress_next = _progress("map_generation")
    processed = 0
    success = 0
    failed = 0

    def on_api_item(item: RealEstateObject, idx: int, total: int) -> None:
        nonlocal processed, success, failed
        processed = idx
        if item.has_error():
            failed += 1
            db.add(
                TaskError(
                    task_id=task.id,
                    cadastral_number=item.cadastral_number,
                    message=item.error or "Ошибка обработки объекта",
                )
            )
            append_log(
                db,
                task,
                level="error",
                message=f"[rosreestr-api] Ошибка объекта: {item.error or 'unknown'}",
                stage="api_lookup",
                cadastral_number=item.cadastral_number,
            )
        else:
            success += 1
            append_log(
                db,
                task,
                level="info",
                message=f"[rosreestr-api] Объект обработан успешно: {item.cadastral_number}",
                stage="api_lookup",
                cadastral_number=item.cadastral_number,
            )
        spent = item.api_price if item.api_price is not None else 0.0
        append_log(
            db,
            task,
            level="info",
            message=(
                f"[rosreestr-api] cost={spent:.2f}, balance={item.api_balance if item.api_balance is not None else 'n/a'}"
            ),
            stage="api_lookup",
            cadastral_number=item.cadastral_number,
        )
        system_state_service.set_api_balance(db, item.api_balance)
        fraction = (processed / total) if total else 0.0
        task.processed_count = processed
        task.successful_count = success
        task.failed_count = failed
        task.progress = min(progress_next - 1, progress_start + round((progress_next - progress_start) * fraction))
        task.updated_at = _utcnow()
        db.add(task)
        db.commit()
        _emit_progress(on_progress)

    results = api_client.get_batch(cadastral_numbers, on_item=on_api_item)
    _append_api_balance_logs(db, task, results)
    lk_balance = system_state_service.refresh_balance_from_lk(db)
    if lk_balance is not None:
        append_log(
            db,
            task,
            level="info",
            message=f"[rosreestr-lk] Баланс по данным ЛК после batch: {lk_balance}",
            stage="api_lookup",
        )
    append_log(
        db,
        task,
        level="info",
        message=f"[rosreestr-api] Batch завершен: total={len(results)}, errors={sum(1 for x in results if x.has_error())}",
        stage="api_lookup",
    )
    db.commit()
    _emit_progress(on_progress)

    _set_stage(db, task, "map_generation", "map-renderer", "Генерация карт и пространственных слоев")
    db.commit()
    _emit_progress(on_progress)
    _apply_lk_and_map_enrichment(db, task, results)
    db.commit()
    _emit_progress(on_progress)

    _set_stage(db, task, "excel_build", "excel-exporter", "Сборка Excel-отчета")
    db.commit()
    _emit_progress(on_progress)
    _finalize_results(db, task, results)
    db.commit()
    _emit_progress(on_progress)


def _set_stage(db: Session, task: Task, stage: str, service: str, message: str) -> None:
    task.stage = stage
    task.status = "processing"
    task.progress = _progress(stage)
    task.updated_at = _utcnow()
    append_log(db, task, level="info", message=f"[{service}] {message}", stage=stage)
    db.add(task)
    db.flush()


def _append_api_balance_logs(db: Session, task: Task, results: list[RealEstateObject]) -> None:
    latest_balance: float | None = None
    total_spent = 0.0
    for item in results:
        spent = item.api_price if item.api_price is not None else 0.0
        total_spent += spent
        if item.api_balance is not None:
            latest_balance = item.api_balance
    system_state_service.set_api_balance(db, latest_balance)
    if results:
        append_log(
            db,
            task,
            level="info",
            message=(
                f"[rosreestr-api] Итого по batch: потрачено={total_spent:.2f}, "
                f"актуальный_баланс={latest_balance if latest_balance is not None else 'n/a'}"
            ),
            stage="api_lookup",
        )


def _apply_lk_and_map_enrichment(db: Session, task: Task, results: list[RealEstateObject]) -> None:
    if runtime_settings.use_map_generation():
        append_log(
            db,
            task,
            level="info",
            message="[map-renderer] Запущена генерация карт (только земельные участки)",
            stage="map_generation",
        )
        maps_dir = Path(TASK_STORAGE_ROOT) / task.id / "result" / "maps"
        map_service = RuntimeMapService()
        map_success, map_missed = map_service.generate_maps(results, maps_dir)
        append_log(
            db,
            task,
            level="info",
            message=f"[map-renderer] Завершено: generated={map_success}, missed={map_missed}",
            stage="map_generation",
        )


def _finalize_results(db: Session, task: Task, results: list[RealEstateObject]) -> None:
    success = sum(1 for item in results if not item.has_error())
    failed = len(results) - success
    partial = failed > 0 and success > 0

    result_dir = Path(TASK_STORAGE_ROOT) / task.id / "result"
    report_name, report_path = build_excel_report(task_id=task.id, target_dir=result_dir, results=results, partial=partial)
    task.report_name = report_name
    task.result_file_url = f"/storage/tasks/{task.id}/result/{report_path.name}"

    map_url_by_cadastral: dict[str, str] = {}
    storage = ObjectStorageService()
    if storage.is_configured():
        try:
            report_key = f"tasks/{task.id}/result/{report_path.name}"
            task.result_file_url = storage.upload_file(report_path, report_key, guess_content_type(report_path))

            maps_dir = result_dir / "maps"
            if maps_dir.exists():
                for item in results:
                    if not item.map_image_path:
                        continue
                    map_path = Path(item.map_image_path)
                    if not map_path.exists():
                        continue
                    map_key = f"tasks/{task.id}/result/maps/{map_path.name}"
                    map_url_by_cadastral[item.cadastral_number] = storage.upload_file(
                        map_path,
                        map_key,
                        guess_content_type(map_path),
                    )
            append_log(
                db,
                task,
                level="info",
                message="[storage] Артефакты выгружены в Object Storage, локальные копии удалены",
                stage="excel_build",
            )
            if report_path.exists():
                report_path.unlink(missing_ok=True)
            if maps_dir.exists():
                for p in maps_dir.glob("*"):
                    if p.is_file():
                        p.unlink(missing_ok=True)
                maps_dir.rmdir()
        except Exception as exc:
            append_log(
                db,
                task,
                level="warning",
                message=f"[storage] Ошибка выгрузки в Object Storage: {exc}. Используем локальные файлы.",
                stage="excel_build",
            )
    else:
        append_log(
            db,
            task,
            level="info",
            message="[storage] Object Storage выключен или не сконфигурирован, используем локальные файлы",
            stage="excel_build",
        )

    task.result_preview = build_result_preview(
        results,
        partial,
        task_id=task.id,
        map_url_by_cadastral=map_url_by_cadastral,
    )
    task.has_partial_result = partial
    task.processed_count = len(results)
    task.successful_count = success
    task.failed_count = failed
    task.progress = 100
    if failed == 0:
        task.stage = "done"
        task.status = "completed"
    elif success == 0:
        task.stage = "error"
        task.status = "failed"
    else:
        task.stage = "done"
        task.status = "warning"

    if failed > 0:
        append_log(
            db,
            task,
            level="warning",
            message="[storage] Сформирован частичный отчет",
            stage=task.stage,
        )
    else:
        append_log(
            db,
            task,
            level="info",
            message="[storage] Пайплайн завершен успешно",
            stage="done",
        )
    db.add(task)


def _fail_task(db: Session, task: Task, reason: str, on_progress: Callable[[], None] | None = None) -> None:
    task.status = "failed"
    task.stage = "error"
    task.updated_at = _utcnow()
    append_log(db, task, level="error", message=f"[pipeline] {reason}", stage="error")
    db.add(task)
    db.commit()
    _emit_progress(on_progress)


def _progress(stage: str) -> int:
    order = ["queued", "parsing", "api_lookup", "map_generation", "excel_build", "done"]
    if stage not in order:
        return 0
    idx = order.index(stage)
    return round((idx / (len(order) - 1)) * 100)


def _emit_progress(on_progress: Callable[[], None] | None) -> None:
    if not on_progress:
        return
    try:
        on_progress()
    except Exception:
        return
