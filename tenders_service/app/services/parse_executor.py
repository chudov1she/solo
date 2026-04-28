"""Синхронное выполнение прогона (вызывается из thread pool / coordinator)."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from decimal import Decimal
from urllib.parse import urlparse

from sqlalchemy.orm import Session

from app.constants import CATEGORY_KEYS
from app.models.parse_run import ParseRun, ParseRunItem, ParseRunPlatformStat
from app.services import filter_pipeline, snapshot_service
from app.services.raw_collector import collect_raw_blocking

logger = logging.getLogger(__name__)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _href_norm(t: dict) -> str:
    return (t.get("href") or "").strip()


def _is_informative_href(href: str) -> bool:
    """True only for links that identify a concrete tender, not a site root."""
    if not href:
        return False
    try:
        parsed = urlparse(href)
    except Exception:
        return False
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return False
    path = (parsed.path or "").strip()
    has_specific_path = path not in ("", "/")
    has_extra_parts = bool((parsed.query or "").strip() or (parsed.fragment or "").strip())
    return has_specific_path or has_extra_parts


def _no_href_key(platform_code: str, t: dict) -> tuple[str, str, str, str, str, str]:
    """Совпадает с логикой дедупликации в email/dispatch для тендеров без href."""
    return (
        platform_code,
        _href_norm(t),
        (str(t.get("name") or "")).strip(),
        (str(t.get("company") or "")).strip(),
        str(t.get("uniknumber") or ""),
        str(t.get("date_to_display") or ""),
    )


def _build_filtered_lookup(
    filtered: dict[str, list],
) -> tuple[set[str], set[tuple[str, str, str, str, str, str]]]:
    """Отобранные тендеры: по нормализованному href и по ключу без href."""
    filtered_hrefs: set[str] = set()
    filtered_keys: set[tuple[str, str, str, str, str, str]] = set()
    for code, f_items in filtered.items():
        for t in f_items or []:
            h = _href_norm(t)
            if _is_informative_href(h):
                filtered_hrefs.add(h)
            else:
                filtered_keys.add(_no_href_key(code, t))
    return filtered_hrefs, filtered_keys


def _item_in_filtered(
    platform_code: str,
    t: dict,
    filtered_hrefs: set[str],
    filtered_keys: set[tuple[str, str, str, str, str, str]],
) -> bool:
    h = _href_norm(t)
    if _is_informative_href(h):
        return h in filtered_hrefs
    return _no_href_key(platform_code, t) in filtered_keys


def _pick_llm_branch(enriched: dict) -> tuple[str, dict]:
    """Блок LLM по ветке (после пайплайна на enriched)."""
    pk0 = str(enriched.get("_primary_category_key") or "").strip()
    if pk0:
        b = enriched.get(f"_llm_{pk0}") or {}
        if b:
            return pk0, b
    for k in CATEGORY_KEYS:
        b = enriched.get(f"_llm_{k}") or {}
        if b:
            return k, b
    return "valuation", {}


def _log_and_broadcast(db: Session, run_id: int, level: str, message: str, stage: str | None = None, platform_code: str | None = None) -> None:
    """Добавить лог в БД и отправить по WebSocket."""
    from app.models.parse_run_log import ParseRunLog
    from app.services.parse_state_hub import publish_parse_event_from_thread

    db.add(
        ParseRunLog(
            run_id=run_id,
            level=level,
            message=message,
            stage=stage,
            platform_code=platform_code,
        )
    )
    db.commit()

    publish_parse_event_from_thread(
        {
            "type": "parse_log",
            "run_id": run_id,
            "level": level,
            "message": message,
            "stage": stage,
            "platform_code": platform_code,
        }
    )


def _persist_run_totals(db: Session, run_id: int, total_found: int, total_filtered: int) -> None:
    """Промежуточные счётчики в БД — чтобы GET /runs и прогресс-бар были актуальны во время прогона."""
    row = db.get(ParseRun, run_id)
    if row:
        row.total_found = total_found
        row.total_filtered = total_filtered
        db.commit()


def _broadcast_run_update(run_id: int, status: str, total_found: int, total_filtered: int) -> None:
    """Отправить обновление прогона по WebSocket."""
    from app.services.parse_state_hub import publish_parse_event_from_thread

    publish_parse_event_from_thread(
        {
            "type": "run_update",
            "run_id": run_id,
            "status": status,
            "total_found": total_found,
            "total_filtered": total_filtered,
        }
    )


def execute_parse_run_sync(run_id: int, trigger_type: str) -> dict:
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        run = db.get(ParseRun, run_id)
        if not run:
            return {"ok": False, "error": "run not found"}
        snapshot = snapshot_service.build_snapshot_for_run(db, task_id=run.task_id)
        run.settings_snapshot_json = snapshot_service.snapshot_json(snapshot)
        run.settings_version = int(snapshot.get("settings_version") or 1)
        run.status = "running"
        run.started_at = utcnow()
        run.error_text = None
        db.commit()
        
        # Лог: начало парсинга
        _log_and_broadcast(db, run_id, "info", "Парсинг запущен", stage="start")

        # Сбор тендеров
        _log_and_broadcast(db, run_id, "info", "Начало сбора тендеров с площадок", stage="collect")
        
        raw = collect_raw_blocking(snapshot)
        
        # Лог по каждой площадке
        for platform_code, items in raw.items():
            _log_and_broadcast(
                db, run_id, "info", 
                f"Собрано тендеров: {len(items)}", 
                stage="collect", 
                platform_code=platform_code
            )
        
        # Обновить прогон после сбора
        found_total_partial = sum(len(v or []) for v in raw.values())
        _persist_run_totals(db, run_id, found_total_partial, 0)
        _broadcast_run_update(run_id, "running", found_total_partial, 0)
        
        # Фильтрация
        _log_and_broadcast(db, run_id, "info", "Начало фильтрации и анализа", stage="filter")
        
        filtered, flat_enriched = filter_pipeline.run_pipeline(snapshot, raw)
        news_items_for_email = [
            t for t in flat_enriched if str(t.get("item_type") or "tender").strip().lower() == "news"
        ]

        found_total = sum(len(v or []) for v in raw.values())
        filtered_total = sum(len(v or []) for v in filtered.values())
        
        # Лог результата фильтрации
        _log_and_broadcast(
            db, run_id, "info",
            f"Фильтрация завершена. Отобрано: {filtered_total} из {found_total}",
            stage="filter"
        )
        
        # Обновить прогон после фильтрации
        _persist_run_totals(db, run_id, found_total, filtered_total)
        _broadcast_run_update(run_id, "running", found_total, filtered_total)

        db.query(ParseRunPlatformStat).filter(ParseRunPlatformStat.run_id == run_id).delete()
        db.query(ParseRunItem).filter(ParseRunItem.run_id == run_id).delete()

        for code, items in raw.items():
            f_items = filtered.get(code) or []
            db.add(
                ParseRunPlatformStat(
                    run_id=run_id,
                    platform_code=code,
                    found=len(items),
                    filtered=len(f_items),
                )
            )
        
        # Сохраняем ВСЕ тендеры (и прошедшие, и отброшенные)
        filtered_hrefs, filtered_keys = _build_filtered_lookup(filtered)

        raw_total = sum(len(v or []) for v in raw.values())
        if raw_total != len(flat_enriched):
            logger.warning(
                "run %s: размер flat после пайплайна (%s) не совпал с сырым сбором (%s)",
                run_id,
                len(flat_enriched),
                raw_total,
            )

        flat_i = 0
        seen_items: set[tuple[str, str, str, str]] = set()
        for code, items in raw.items():
            for _t in items:
                enriched = flat_enriched[flat_i]
                flat_i += 1

                href = enriched.get("href") or ""
                dedupe_key = (
                    str(code or ""),
                    str(enriched.get("uniknumber") or "").strip(),
                    str(href).strip(),
                    str(enriched.get("name") or "").strip(),
                )
                if dedupe_key in seen_items:
                    continue
                seen_items.add(dedupe_key)
                item_type = str(enriched.get("item_type") or "tender").strip().lower()
                passed_filter = (
                    False
                    if item_type != "tender"
                    else _item_in_filtered(code, enriched, filtered_hrefs, filtered_keys)
                )

                pk = str(enriched.get("_primary_category_key") or "valuation")
                _pk_llm, llm = _pick_llm_branch(enriched)
                reg_conf = enriched.get("_regex_confidence")
                llm_res = bool(llm["result"]) if llm and "result" in llm else None
                llm_conf = llm.get("confidence") if llm else None

                llm_reason_db = None
                if llm:
                    lr = llm.get("reason")
                    if lr is not None and str(lr).strip():
                        llm_reason_db = str(lr).strip()
                    elif llm.get("skipped"):
                        llm_reason_db = str(llm.get("reason") or "Решение по regex (LLM отключён)").strip()

                primary_reason = None
                if not passed_filter:
                    price_reason = enriched.get("_price_reason")
                    if not enriched.get("_price_pass"):
                        if price_reason == "no_amount":
                            primary_reason = "Тендер без суммы (отключено в настройках)"
                        elif price_reason == "below_min_amount":
                            primary_reason = f"Сумма ниже минимальной ({enriched.get('sum')} < мин.)"
                        elif price_reason == "bad_sum":
                            primary_reason = "Некорректная сумма"
                        else:
                            primary_reason = "Не прошёл по минимальной сумме"
                    elif enriched.get(f"_{pk}_status") == "no":
                        primary_reason = f"Regex: нет ключевых слов ({pk})"
                    elif llm_res is False:
                        primary_reason = llm_reason_db or "LLM: не релевантно"
                    else:
                        primary_reason = "Не прошёл фильтрацию"

                db.add(
                    ParseRunItem(
                        run_id=run_id,
                        platform_code=code,
                        item_type=item_type if item_type else "tender",
                        href=href,
                        company=enriched.get("company"),
                        name=str(enriched.get("name") or ""),
                        uniknumber=enriched.get("uniknumber"),
                        price_display=enriched.get("price_display"),
                        sum=_to_decimal(enriched.get("sum")),
                        date_to_display=enriched.get("date_to_display"),
                        category=enriched.get("category"),
                        passed_filter=passed_filter,
                        primary_reason=("Новость / не тендер" if item_type != "tender" else primary_reason),
                        price_pass=bool(enriched["_price_pass"]) if "_price_pass" in enriched else None,
                        regex_status=str(enriched["_regex_status"])
                        if enriched.get("_regex_status")
                        else None,
                        regex_confidence=Decimal(str(reg_conf)) if reg_conf is not None else None,
                        llm_result=llm_res,
                        llm_confidence=Decimal(str(llm_conf)) if llm_conf is not None else None,
                        llm_reason=llm_reason_db,
                        raw_payload_json=json.dumps(enriched, ensure_ascii=False, default=str),
                    )
                )

        # Коммитим статистику и тендеры
        db.commit()

        run.status = "success"
        run.finished_at = utcnow()
        run.total_found = found_total
        run.total_filtered = filtered_total
        
        # Итоговый лог
        _log_and_broadcast(
            db, run_id, "success",
            f"Парсинг завершён успешно. Найдено: {found_total}, отобрано: {filtered_total}",
            stage="complete"
        )

        try:
            from app.email.dispatch import send_parse_run_digest_if_configured

            send_parse_run_digest_if_configured(
                db,
                run_id,
                filtered,
                news_items=news_items_for_email,
                log_fn=_log_and_broadcast,
            )
        except Exception:
            logger.exception("parse run %s: рассылка email завершилась ошибкой", run_id)
        
        # Финальное обновление прогона
        _broadcast_run_update(run_id, "success", found_total, filtered_total)
        
        return {
            "ok": True,
            "run_id": run_id,
            "status": "success",
            "total_found": found_total,
            "total_filtered": filtered_total,
        }
    except Exception as exc:
        logger.exception("parse run %s failed", run_id)
        try:
            run = db.get(ParseRun, run_id)
            if run:
                run.status = "failed"
                run.finished_at = utcnow()
                run.error_text = str(exc)
                
                # Лог ошибки
                _log_and_broadcast(
                    db, run_id, "error",
                    f"Парсинг завершился ошибкой: {str(exc)}",
                    stage="error"
                )
                
                # Обновление прогона при ошибке
                _broadcast_run_update(run_id, "failed", 0, 0)
        except Exception:
            db.rollback()
        return {"ok": False, "run_id": run_id, "status": "failed", "error": str(exc)}
    finally:
        db.close()


def _to_decimal(val) -> Decimal | None:
    if val is None or val == "":
        return None
    try:
        return Decimal(str(val))
    except Exception:
        return None
