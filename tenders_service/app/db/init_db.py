from app.core import runtime as runtime_settings
from app.db.base import Base
from app.db.migrate_parse_run_items import migrate_parse_run_items, migrate_regex_target_field_legacy
from app.services.parse_run_service import repair_passed_filter_after_migration
from app.db.migrate_regex import migrate_regex_filter_rules
from app.db.migrate_tender_tasks import migrate_tender_tasks
from app.db.seed import seed_llm_profiles_if_empty, seed_platforms_if_empty, seed_regex_rules_if_empty
from app.db.session import SessionLocal, engine
from app.models import (  # noqa: F401 — регистрация таблиц в metadata
    AppSetting,
    EmailSentHref,
    LlmProfile,
    ParseRun,
    ParseRunItem,
    ParseRunPlatformStat,
    Platform,
    RegexFilterRule,
    SchedulerJob,
    SchedulerJobExecution,
    TenderTask,
)


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    migrate_regex_filter_rules(engine)
    migrate_tender_tasks(engine)
    migrate_parse_run_items(engine)
    migrate_regex_target_field_legacy(engine)
    db = SessionLocal()
    try:
        repair_passed_filter_after_migration(db)
        runtime_settings.seed_app_settings_from_env_defaults(db)
        db.flush()
        runtime_settings.sync_env_controlled_settings(db)
        seed_platforms_if_empty(db)
        seed_llm_profiles_if_empty(db)
        seed_regex_rules_if_empty(db)
        db.commit()
        runtime_settings.refresh_runtime_settings(db)
    finally:
        db.close()
