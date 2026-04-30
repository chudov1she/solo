"""Отправка SMTP-дайджеста после прогона парсера."""

from __future__ import annotations

import logging
import re
import smtplib
from datetime import date
from datetime import datetime, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any
from urllib.parse import urlparse

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import runtime as rt
from app.core.config import settings as app_settings
from app.email.body_html import TenderMailBodyBuilder, html_to_plain, tender_dict_to_namespace
from app.models.email_sent_href import EmailSentHref

logger = logging.getLogger(__name__)

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _parse_recipients(raw: str) -> list[str]:
    out: list[str] = []
    for part in (raw or "").split(","):
        e = part.strip().lower()
        if e and _EMAIL_RE.match(e):
            out.append(e)
    return out


def _already_sent_hrefs(db: Session, hrefs: list[str]) -> set[str]:
    if not hrefs:
        return set()
    q = db.query(EmailSentHref.href).filter(EmailSentHref.href.in_(hrefs))
    return {row[0] for row in q.all()}


def _is_informative_href(href: str) -> bool:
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


def _send_smtp_html(
    *,
    recipients: list[str],
    subject: str,
    html_body: str,
) -> bool:
    server = (app_settings.smtp_server or "").strip()
    sender = (app_settings.email_sender or "").strip()
    password = app_settings.email_password or ""
    port = int(app_settings.smtp_port or 587)

    if not server or not sender or not password:
        logger.warning("SMTP: не заданы smtp_server / email_sender / email_password в окружении.")
        return False
    if not recipients:
        logger.warning("SMTP: нет валидных получателей.")
        return False

    msg = MIMEMultipart("alternative")
    msg["From"] = sender
    msg["To"] = ", ".join(recipients)
    msg["Subject"] = subject
    msg.set_charset("utf-8")

    plain = html_to_plain(html_body)
    part1 = MIMEText(plain, "plain", "utf-8")
    part1.set_charset("utf-8")
    msg.attach(part1)

    part2 = MIMEText(html_body, "html", "utf-8")
    part2.set_charset("utf-8")
    msg.attach(part2)

    try:
        logger.info("SMTP: подключение к %s:%s", server, port)
        with smtplib.SMTP(server, port, timeout=60) as smtp:
            smtp.starttls()
            smtp.login(sender, password)
            smtp.send_message(msg)
        logger.info("SMTP: письмо отправлено получателям: %s", ", ".join(recipients))
        return True
    except smtplib.SMTPException:
        logger.exception("SMTP: ошибка отправки")
        return False
    except OSError:
        logger.exception("SMTP: сетевая ошибка")
        return False


def send_parse_run_digest_if_configured(
    db: Session,
    run_id: int,
    filtered_by_platform: dict[str, list[dict[str, Any]]],
    news_items: list[dict[str, Any]] | None = None,
    log_fn: Any | None = None,
) -> dict[str, Any]:
    """
    После успешного прогона: если включено в настройках и задан SMTP в env —
    отправить дайджест отфильтрованных тендеров (без уже отправленных href).
    """
    merged = rt.refresh_runtime_settings(db)
    eff = rt.get_effective()

    def _log(level: str, message: str, stage: str | None = "email_send") -> None:
        if log_fn:
            log_fn(db, run_id, level, message, stage=stage)

    if not bool(eff.get("email_send_enabled")):
        _log("info", "Почта: отправка отключена в настройках.")
        return {"success": True, "skipped": True, "reason": "disabled"}

    recipients = _parse_recipients(str(eff.get("email_recipients") or ""))
    if not recipients:
        _log("warning", "Почта: не указаны получатели (валидные email через запятую).")
        return {"success": True, "skipped": True, "reason": "no_recipients"}

    subject_base = str(eff.get("email_subject") or "Актуальные тендеры")
    send_empty = bool(eff.get("email_send_empty"))
    news_items = news_items or []

    tenders_dicts: list[dict[str, Any]] = []
    for _code, items in (filtered_by_platform or {}).items():
        for t in items or []:
            if isinstance(t, dict):
                tenders_dicts.append(t)

    seen_href: set[str] = set()
    seen_key: set[tuple[Any, ...]] = set()
    unique_dicts: list[dict[str, Any]] = []
    hrefs_for_lookup: list[str] = []
    for t in tenders_dicts:
        href = (t.get("href") or "").strip()
        if _is_informative_href(href):
            if href in seen_href:
                continue
            seen_href.add(href)
            hrefs_for_lookup.append(href)
        else:
            key = (
                (t.get("platform") or "").strip(),
                (t.get("name") or "").strip(),
                (t.get("company") or "").strip(),
                str(t.get("uniknumber") or ""),
                str(t.get("date_to_display") or ""),
            )
            if key in seen_key:
                continue
            seen_key.add(key)
        unique_dicts.append(t)

    sent_set = _already_sent_hrefs(db, hrefs_for_lookup)
    duplicate_tenders = 0
    to_send_dicts: list[dict[str, Any]] = []
    for t in unique_dicts:
        href = (t.get("href") or "").strip()
        if _is_informative_href(href):
            if href in sent_set:
                duplicate_tenders += 1
                continue
        to_send_dicts.append(t)

    news_unique: list[dict[str, Any]] = []
    news_seen_href: set[str] = set()
    news_seen_key: set[tuple[str, str, str, str]] = set()
    news_hrefs_for_lookup: list[str] = []
    for n in news_items:
        if not isinstance(n, dict):
            continue
        href = (n.get("href") or "").strip()
        if _is_informative_href(href):
            if href in news_seen_href:
                continue
            news_seen_href.add(href)
            news_hrefs_for_lookup.append(href)
        else:
            key = (
                str(n.get("platform") or "").strip(),
                str(n.get("name") or "").strip(),
                str(n.get("company") or "").strip(),
                str(n.get("date_to_display") or "").strip(),
            )
            if key in news_seen_key:
                continue
            news_seen_key.add(key)
        news_unique.append(n)

    news_sent_set = _already_sent_hrefs(db, news_hrefs_for_lookup)
    duplicate_news = 0
    to_send_news_dicts: list[dict[str, Any]] = []
    for n in news_unique:
        href = (n.get("href") or "").strip()
        if _is_informative_href(href):
            if href in news_sent_set:
                duplicate_news += 1
                continue
        to_send_news_dicts.append(n)

    selected_tenders = len(unique_dicts)
    selected_news = len(news_unique)
    skipped_tenders = max(0, selected_tenders - len(to_send_dicts))
    skipped_news = max(0, selected_news - len(to_send_news_dicts))

    if not to_send_dicts and not to_send_news_dicts and not send_empty:
        _log(
            "info",
            "Почта: нет новых тендеров/новостей для рассылки "
            f"(отобрано: {selected_tenders} тендеров, {selected_news} новостей; "
            f"повторы: {skipped_tenders} и {skipped_news}).",
        )
        return {"success": True, "skipped": True, "reason": "nothing_new"}

    builder = TenderMailBodyBuilder(subject_base)
    tender_namespaces = [tender_dict_to_namespace(d) for d in to_send_dicts]
    news_namespaces = [tender_dict_to_namespace(d) for d in to_send_news_dicts]
    body_html = builder.format_body(tender_namespaces, news_namespaces)
    summary_html = (
        "<div style=\"margin:0 0 16px 0;padding:12px 14px;border:1px solid #dbeafe;"
        "background:#eff6ff;border-radius:10px;color:#1e3a8a;font-size:14px;line-height:1.4;\">"
        "<strong>Сводка рассылки:</strong> "
        f"отобрано {selected_tenders} тендеров и {selected_news} новостей; "
        f"отправлено {len(to_send_dicts)} и {len(to_send_news_dicts)}; "
        f"пропущено как повторы {skipped_tenders} и {skipped_news}."
        "</div>"
    )
    body_html = summary_html + body_html
    today = date.today().strftime("%d.%m.%Y")
    if not to_send_dicts and not to_send_news_dicts and send_empty:
        mail_subject = f"{subject_base} - {today} (пусто)"
    else:
        mail_subject = (
            f"{subject_base} - {today} "
            f"(новых: {len(to_send_dicts)} тенд., {len(to_send_news_dicts)} нов.)"
        )

    _log("info", "Почта: отправка дайджеста…")
    ok = _send_smtp_html(recipients=recipients, subject=mail_subject, html_body=body_html)

    if not ok:
        _log("error", "Почта: не удалось отправить письмо.")
        return {"success": False, "skipped": False, "reason": "smtp_failed"}

    now = datetime.now(timezone.utc)
    new_hrefs = 0
    for t in [*to_send_dicts, *to_send_news_dicts]:
        href = (t.get("href") or "").strip()
        if not _is_informative_href(href):
            continue
        if not href:
            continue
        db.add(EmailSentHref(href=href, sent_at=now))
        new_hrefs += 1
    try:
        db.commit()
    except IntegrityError:
        logger.warning("SMTP: журнал href — конфликт уникальности, откат записей.")
        db.rollback()
    except Exception:
        logger.exception("Не удалось сохранить журнал отправленных ссылок")
        db.rollback()

    _log(
        "success",
        "Почта: отправлено "
        f"({len(to_send_dicts)} тендеров, {len(to_send_news_dicts)} новостей; "
        f"отобрано: {selected_tenders}/{selected_news}; "
        f"повторы пропущены: {skipped_tenders}/{skipped_news}; "
        f"записано новых ссылок: {new_hrefs}; "
        f"dedup по href: {duplicate_tenders}/{duplicate_news}).",
    )
    return {
        "success": True,
        "skipped": False,
        "tenders_in_mail": len(to_send_dicts),
        "news_in_mail": len(to_send_news_dicts),
        "new_hrefs_recorded": new_hrefs,
    }
