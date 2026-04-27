from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.deps.api_key import require_api_key
from app.schemas.tasks import TenderTaskCreate, TenderTaskOut
from app.services import tender_task_service

router = APIRouter(prefix="/tasks", tags=["Задачи"], dependencies=[Depends(require_api_key)])


@router.get("", response_model=list[TenderTaskOut], summary="Список сохранённых задач")
def list_tasks(
    db: Session = Depends(get_db),
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[TenderTaskOut]:
    rows = tender_task_service.list_tasks(db, limit=limit, offset=offset)
    return [TenderTaskOut.model_validate(tender_task_service.task_to_dict(r)) for r in rows]


@router.post("", response_model=TenderTaskOut, summary="Создать задачу")
def create_task(body: TenderTaskCreate, db: Session = Depends(get_db)) -> TenderTaskOut:
    try:
        row = tender_task_service.create_task(
            db,
            name=body.name,
            platform_codes=body.platform_codes,
            days_overrides=body.days_overrides,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return TenderTaskOut.model_validate(tender_task_service.task_to_dict(row))


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Удалить задачу")
def delete_task(task_id: int, db: Session = Depends(get_db)) -> None:
    if not tender_task_service.delete_task(db, task_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
