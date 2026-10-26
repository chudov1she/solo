"""
Оркестратор для торгов torgi.gov.ru:
  1. Скрейп лотов за вчера
  2. Сохраняем новые в БД
  3. Генерируем сводный XLS
  4. AI-анализ для продажи и аренды раздельно
  5. Отправляем письмо с вложениями
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any

import database as db
from email_sender import send_no_new_listings_email
from search_settings_store import load_search_settings
from settings import get_settings
from torgi_ai_analyzer import TorgiAIResult, analyze_torgi_lots
from torgi_excel_generator import create_torgi_excel_report
from torgi_scraper import enrich_lots_with_coordinates, fetch_torgi_lots

import smtplib
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path


def _send_torgi_email(
    recipient_email: str,
    subject: str,
    city: str,
    total_new: int,
    excel_path: Path | str | None,
    ai_sale: TorgiAIResult | None,
    ai_rent: TorgiAIResult | None,
) -> bool:
    settings = get_settings()

    ai_block = ""
    if ai_sale and ai_sale.summary:
        ai_block += f"<p><b>AI (продажа):</b> {ai_sale.summary}</p>"
    if ai_rent and ai_rent.summary:
        ai_block += f"<p><b>AI (аренда):</b> {ai_rent.summary}</p>"

    html_body = f"""
    <html><body>
      <p>Новые лоты городских торгов (нежилые помещения) за
         {datetime.now().strftime('%d.%m.%Y')} — <b>{city}</b>.</p>
      <p>Всего новых лотов: <b>{total_new}</b>.</p>
      {ai_block}
      <p>Сводная таблица XLS и AI-отчёты приложены к письму.</p>
      <br><p>С уважением,<br>Мониторинг торгов</p>
    </body></html>
    """

    msg = MIMEMultipart()
    msg["From"] = settings.email_sender
    msg["To"] = recipient_email
    msg["Subject"] = subject
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    def _attach(file_path: str | Path | None, display_name: str | None = None) -> None:
        if not file_path:
            return
        fp = Path(file_path)
        if not fp.exists():
            return
        name = display_name or fp.name
        with open(fp, "rb") as f:
            part = MIMEApplication(f.read(), Name=name)
        part["Content-Disposition"] = f'attachment; filename="{name}"'
        msg.attach(part)

    _attach(excel_path)
    # AI-HTML файлы не прикладываем: только summary в теле письма.

    server = None
    try:
        server = smtplib.SMTP(settings.smtp_server, settings.smtp_port)
        server.starttls()
        server.login(settings.email_sender, settings.email_password)
        server.send_message(msg)
        print(f"Торги: письмо отправлено на {recipient_email}")
        return True
    except Exception as exc:
        print(f"Торги: ошибка отправки письма: {exc}")
        return False
    finally:
        if server:
            server.quit()


def run_torgi_job(send_email: bool = True, return_artifacts: bool = False):
    settings = get_settings()
    db.init_db()
    runtime_config = load_search_settings()

    # Флаг torgi_enabled: runtime config имеет приоритет над .env
    torgi_on = (
        runtime_config.torgi_enabled
        if runtime_config.torgi_enabled is not None
        else settings.torgi_enabled
    )
    if not torgi_on:
        print("Торги: модуль отключён.")
        return -1

    # Коды регионов: runtime config имеет приоритет
    region_codes = runtime_config.torgi_region_codes or settings.torgi_region_codes

    session = next(db.get_db())

    started_at = datetime.now()
    run = db.TorgiRunHistory(
        started_at=started_at.isoformat(),
        status="started",
        total_lots=0,
        new_lots=0,
        emails_sent=0,
    )
    session.add(run)
    try:
        session.commit()
        session.refresh(run)
    except Exception:
        session.rollback()
        raise
    run_id = run.id

    artifacts: dict[str, Any] = {
        "total_lots": 0,
        "new_lots": 0,
        "excel_path": None,
        "ai_sale_summary": None,
        "ai_rent_summary": None,
        "ai_sale_report_path": None,
        "ai_rent_report_path": None,
        "ai_top_picks_for_email": [],
    }

    try:
        # ── 1. Скрейп (с учётом runtime region_codes) ─────────────────────
        print(
            f"Торги: старт скрейпа region_codes={region_codes!r}",
            flush=True,
        )
        lots = fetch_torgi_lots(region_codes=region_codes)
        run.total_lots = len(lots)
        print(f"Торги: скрейп завершён, lots={len(lots)}", flush=True)

        # Координаты: point из detail-карточки torgi (в /search их нет).
        lots = enrich_lots_with_coordinates(lots)

        # ── 2. Каталог + legacy torgi_lots ────────────────────────────────
        from catalog_store import upsert_property_observation

        new_lots: list[dict[str, Any]] = []
        for idx, lot in enumerate(lots, start=1):
            try:
                _, is_new = upsert_property_observation(
                    session,
                    address=lot.get("address", ""),
                    area=lot.get("area"),
                    price=lot.get("start_price"),
                    url=lot.get("url") or "",
                    source="torgi",
                    city=lot.get("city") or "",
                    description=lot.get("description") or "",
                    transaction_type=lot.get("transaction_type"),
                    lot_code=lot.get("lot_code"),
                    title=lot.get("lot_name") or lot.get("address"),
                    coords=lot.get("coords") if isinstance(lot.get("coords"), dict) else None,
                    # Фото torgi не храним (TLS в браузере / лимит proxy).
                    image_url=None,
                    # Nominatim только если у лота нет point — иначе центр города.
                    geocode=not bool(lot.get("coords")),
                )
                session.commit()
                if is_new:
                    new_lots.append(lot)
                if db.is_torgi_lot_new(session, lot["lot_code"]):
                    try:
                        db.add_torgi_lot(session, lot)
                    except Exception:
                        session.rollback()
            except Exception as exc:
                session.rollback()
                print(f"Torgi catalog upsert failed lot={lot.get('lot_code')}: {exc}", flush=True)
            if idx % 25 == 0:
                print(f"Торги: каталог {idx}/{len(lots)}", flush=True)

        run.new_lots = len(new_lots)
        print(f"Торги: в каталог новых={len(new_lots)}", flush=True)

        recipients = runtime_config.recipient_emails or [settings.recipient_email]
        recipients = [r for r in recipients if r]
        # Email опционален: основной канал — веб-каталог.
        send_email = bool(send_email) and bool(runtime_config.email_send_enabled)

        artifacts["total_lots"] = len(lots)
        artifacts["new_lots"] = len(new_lots)

        if not new_lots:
            subj = (
                f"Торги {datetime.now().strftime('%d.%m.%Y')}: новых лотов нет"
            )
            if send_email:
                for recipient in recipients:
                    sent = send_no_new_listings_email(subject=subj, recipient_email=recipient)
                    run.emails_sent += 1 if sent else 0
        else:
            # ── 3. Excel ──────────────────────────────────────────────────
            excel_path = create_torgi_excel_report(new_lots)
            artifacts["excel_path"] = excel_path

            # ── 4. AI раздельно по типу сделки (с учётом transaction_type фильтра) ─
            tx_type = runtime_config.torgi_transaction_type or "all"
            sale_lots = (
                [l for l in new_lots if l.get("transaction_type") == "sale"]
                if tx_type in ("all", "sale")
                else []
            )
            rent_lots = (
                [l for l in new_lots if l.get("transaction_type") == "rent"]
                if tx_type in ("all", "rent")
                else []
            )

            # AI-анализ torgi снят с продукта.
            ai_sale: TorgiAIResult | None = None
            ai_rent: TorgiAIResult | None = None
            artifacts["ai_sale_summary"] = None
            artifacts["ai_rent_summary"] = None
            artifacts["ai_sale_report_path"] = None
            artifacts["ai_rent_report_path"] = None

            artifacts["ai_top_picks_for_email"] = []

            # ── 5. Письмо ─────────────────────────────────────────────────
            if send_email:
                subject = (
                    f"Городские торги (нежилые) — {datetime.now().strftime('%d.%m.%Y')} "
                    f"— {len(new_lots)} новых лотов"
                )
                for recipient in recipients:
                    sent = _send_torgi_email(
                        recipient_email=recipient,
                        subject=subject,
                        city="Москва и Санкт-Петербург",
                        total_new=len(new_lots),
                        excel_path=excel_path,
                        ai_sale=ai_sale,
                        ai_rent=ai_rent,
                    )
                    run.emails_sent += 1 if sent else 0

            run.details_json = json.dumps(
                {
                    "new_sale_lots": len(sale_lots),
                    "new_rent_lots": len(rent_lots),
                    "ai_sale_summary": ai_sale.summary if ai_sale else None,
                    "ai_sale_error": ai_sale.error if ai_sale else None,
                    "ai_rent_summary": ai_rent.summary if ai_rent else None,
                    "ai_rent_error": ai_rent.error if ai_rent else None,
                },
                ensure_ascii=False,
            )

        run.status = "success"
    except Exception as exc:
        run.status = "failed"
        run.error_message = str(exc)
        raise
    finally:
        run.finished_at = datetime.now().isoformat()
        try:
            session.commit()
        except Exception:
            session.rollback()
            raise
        session.close()

    if return_artifacts:
        return run_id, artifacts
    return run_id
