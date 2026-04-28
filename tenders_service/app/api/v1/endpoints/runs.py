from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.deps.api_key import require_api_key
from app.schemas.runs import ParseRunOut, ParseRunTriggerResponse, RunCreateRequest
from app.services import parse_run_service, tender_task_service
from app.services.parse_coordinator import coordinator
from app.services.run_export_service import (
    XLSX_MEDIA_TYPE,
    build_run_export_xlsx,
    content_disposition,
)

router = APIRouter(prefix="/runs", tags=["Прогоны"], dependencies=[Depends(require_api_key)])


@router.post("", response_model=ParseRunTriggerResponse, summary="Запустить прогон")
async def create_run(body: RunCreateRequest, db: Session = Depends(get_db)) -> ParseRunTriggerResponse:
    if body.task_id is not None and tender_task_service.get_task(db, body.task_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    out = await coordinator.trigger(trigger_type="api", wait=body.wait, task_id=body.task_id)
    return ParseRunTriggerResponse.model_validate(out)


@router.get("", response_model=list[ParseRunOut], summary="Список прогонов")
def list_runs(
    db: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[ParseRunOut]:
    rows = parse_run_service.list_runs(db, limit=limit, offset=offset)
    return [ParseRunOut.model_validate(parse_run_service.run_to_dict(r)) for r in rows]


@router.get("/{run_id}", response_model=ParseRunOut, summary="Прогон по id")
def get_run(run_id: int, db: Session = Depends(get_db)) -> ParseRunOut:
    r = parse_run_service.get_run(db, run_id)
    if not r:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")
    return ParseRunOut.model_validate(parse_run_service.run_to_dict(r))


@router.get("/{run_id}/platform-stats", summary="Статистика по площадкам")
def get_platform_stats(run_id: int, db: Session = Depends(get_db)) -> list[dict]:
    r = parse_run_service.get_run(db, run_id)
    if not r:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")
    stats = parse_run_service.list_platform_stats(db, run_id)
    return [parse_run_service.platform_stat_to_dict(s) for s in stats]


@router.get("/{run_id}/items", summary="Элементы прогона")
def get_run_items(
    run_id: int,
    db: Session = Depends(get_db),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    search: str | None = Query(None, description="Подстрока по названию, компании или номеру"),
    platform: str | None = Query(None, description="Код площадки"),
    selected: str | None = Query(
        "all",
        description="all | passed | rejected — фильтр по итогу пайплайна",
    ),
    sort: str | None = Query(
        "selected_first",
        description="selected_first — отобранные сверху; id — по порядку сохранения",
    ),
) -> dict:
    r = parse_run_service.get_run(db, run_id)
    if not r:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")
    sel_norm = (selected or "all").strip().lower()
    if sel_norm not in {"all", "passed", "rejected"}:
        sel_norm = "all"
    sort_norm = (sort or "selected_first").strip().lower()
    if sort_norm not in {"selected_first", "id"}:
        sort_norm = "selected_first"

    items, total = parse_run_service.list_run_items(
        db,
        run_id,
        limit=limit,
        offset=offset,
        search=search,
        platform_code=platform,
        selected=sel_norm,
        sort=sort_norm,
    )
    legacy_null = parse_run_service.migration_legacy_null_selection(db, run_id)
    return {
        "items": [parse_run_service.item_to_dict(i, legacy_null=legacy_null) for i in items],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/{run_id}/logs", summary="Логи прогона")
def get_run_logs(
    run_id: int,
    db: Session = Depends(get_db),
    limit: int = Query(500, ge=1, le=1000),
) -> list[dict]:
    r = parse_run_service.get_run(db, run_id)
    if not r:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")
    from app.models.parse_run_log import ParseRunLog
    logs = db.query(ParseRunLog).filter(ParseRunLog.run_id == run_id).order_by(ParseRunLog.created_at.desc()).limit(limit).all()
    return [
        {
            "id": log.id,
            "level": log.level,
            "message": log.message,
            "stage": log.stage,
            "platform_code": log.platform_code,
            "created_at": log.created_at.isoformat() if log.created_at else None,
        }
        for log in logs
    ]


@router.get("/{run_id}/export-file", summary="Экспорт прогона в Excel")
def export_run_file(
    run_id: int,
    db: Session = Depends(get_db),
) -> Response:
    run = parse_run_service.get_run(db, run_id)
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")
    content, filename = build_run_export_xlsx(db, run)
    return Response(
        content=content,
        media_type=XLSX_MEDIA_TYPE,
        headers={"Content-Disposition": content_disposition(filename)},
    )


@router.delete("/{run_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Удалить прогон")
def delete_run(run_id: int, db: Session = Depends(get_db)) -> None:
    r = parse_run_service.get_run(db, run_id)
    if not r:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")
    db.delete(r)
    db.commit()
