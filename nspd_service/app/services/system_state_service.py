from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from app.models.system_state import SystemState

logger = logging.getLogger(__name__)


def _get_or_create_state(db: Session) -> SystemState:
    state = db.get(SystemState, 1)
    if state is None:
        state = SystemState(id=1, api_balance=None)
        db.add(state)
        db.flush()
    return state


def set_api_balance(db: Session, balance: float | None) -> None:
    if balance is None:
        return
    state = _get_or_create_state(db)
    state.api_balance = balance
    db.add(state)


def get_api_balance(db: Session) -> float | None:
    """Всегда материализует строку id=1 (при отсутствии — создаёт с api_balance=NULL)."""
    state = _get_or_create_state(db)
    return state.api_balance


def refresh_balance_from_lk(db: Session) -> float | None:
    """Запросить актуальный баланс у ЛК (type=balance) и сохранить в system_state.

    При наличии ``ROSREESTR_API_KEY`` запрос выполняется **даже при api_simulation_mode**:
    эмуляция относится к задачам, а баланс ЛК — отдельный read-only запрос для UI/мониторинга.

    Если ключа нет или ЛК не вернул число — возвращается последнее значение из БД (может быть None).
    """
    from app.services.task_runtime_api_service import RuntimeAPIClient

    client = RuntimeAPIClient()
    if not client.api_key:
        logger.warning("refresh_balance_from_lk: ROSREESTR_API_KEY не задан — баланс в БД не обновляется с ЛК")
        return get_api_balance(db)

    live = client.get_balance(ignore_simulation=True)
    if live is None:
        logger.warning(
            "refresh_balance_from_lk: ЛК не вернул числовой баланс (см. логи RuntimeAPIClient) — в БД оставлено прежнее значение"
        )
        return get_api_balance(db)

    set_api_balance(db, live)
    db.flush()
    return live
