from sqlalchemy import inspect, text

from app.core import runtime as runtime_settings
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.models.app_setting import AppSetting  # noqa: F401
from app.models.system_state import SystemState
from app.models.task import Task, TaskError, TaskLog, TaskSourceFile  # noqa: F401


def _ensure_task_source_file_object_key_column() -> None:
    insp = inspect(engine)
    try:
        columns = {col["name"] for col in insp.get_columns("task_source_files")}
    except Exception:
        return
    if "object_key" in columns:
        return
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE task_source_files ADD COLUMN object_key VARCHAR(512)"))


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    _ensure_task_source_file_object_key_column()
    db = SessionLocal()
    try:
        if db.get(SystemState, 1) is None:
            db.add(SystemState(id=1, api_balance=None))
        runtime_settings.seed_app_settings_from_env_defaults(db)
        db.flush()
        runtime_settings.sync_env_controlled_settings(db)
        db.commit()
    finally:
        db.close()
