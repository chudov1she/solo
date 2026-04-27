"""Сборка HTML-тела письма (адаптация логики из TendersParser/src/email/email_sender.py)."""

from __future__ import annotations

import html as html_lib
import logging
import re
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from typing import Any

logger = logging.getLogger(__name__)


class TenderMailBodyBuilder:
    def __init__(self, subject_prefix: str) -> None:
        self.subject_prefix = subject_prefix
        template_path = Path(__file__).resolve().parent / "email_template.html"
        self.template_path = template_path

    def _normalize_text(self, value: str | None) -> str:
        if not value:
            return ""
        return " ".join(str(value).split())

    def _apply_russian_nbsp(self, text: str) -> str:
        if not text:
            return ""
        return re.sub(
            r"(?<!\S)(в|к|с|у|о|и|а|на|по|из|от|до|за|об|во|ко|со|при|для)\s+",
            r"\1&nbsp;",
            text,
            flags=re.IGNORECASE,
        )

    def _format_tender_html(self, tender: Any, index: int) -> str:
        date_to_str = getattr(tender, "date_to_display", None) or (
            tender.date_to.strftime("%d.%m.%Y") if getattr(tender, "date_to", None) else "Не указана"
        )
        price_str = getattr(tender, "price_display", None) or "Не указана"
        unik = getattr(tender, "uniknumber", None)
        uniknumber_str = f"№{unik}" if unik else "№ не указан"

        name_escaped = self._apply_russian_nbsp(html_lib.escape(self._normalize_text(getattr(tender, "name", ""))))
        company_escaped = self._apply_russian_nbsp(html_lib.escape(self._normalize_text(getattr(tender, "company", ""))))
        platform_escaped = html_lib.escape(self._normalize_text(getattr(tender, "platform", "")))
        uniknumber_escaped = html_lib.escape(uniknumber_str)
        date_to_escaped = html_lib.escape(str(date_to_str))
        href_escaped = html_lib.escape(getattr(tender, "href", "") or "")

        categories_raw = (
            getattr(tender, "category", None)
            or getattr(tender, "_categories", None)
            or getattr(tender, "categories", None)
            or []
        )
        if isinstance(categories_raw, str):
            categories_list = [categories_raw]
        else:
            categories_list = [str(c) for c in categories_raw if c]
        categories_text = ", ".join(categories_list) if categories_list else ""
        categories_html = ""
        if categories_text:
            categories_escaped = self._apply_russian_nbsp(html_lib.escape(self._normalize_text(categories_text)))
            categories_html = f'<div class="item-details"><strong>Категория:</strong> {categories_escaped}</div>'

        price_class = "price" if price_str != "Не указана" else ""
        if price_str != "Не указана":
            price_escaped = html_lib.escape(self._normalize_text(str(price_str)))
            price_html = f'<span class="{price_class}">{price_escaped}</span>'
        else:
            price_html = "Не указана"

        return f'''<div class="item">
<span class="item-number">{index}</span>
<div class="item-content">
<div class="item-title">{name_escaped}</div>
<div class="item-details">
<span class="platform-badge">{platform_escaped}</span>
<span class="date-badge">📅 До {date_to_escaped}</span>
</div>
<div class="item-details">
<strong>Компания:</strong> {company_escaped}
</div>
<div class="item-details">
<strong>Номер:</strong> {uniknumber_escaped}
</div>
<div class="item-details">
<strong>Стоимость работ:</strong> {price_html}
</div>
{categories_html}
<a href="{href_escaped}" class="item-link" target="_blank">Открыть тендер →</a>
</div>
</div>'''

    def _format_news_html(self, news: Any, index: int) -> str:
        date_to_str = getattr(news, "date_to_display", None) or (
            news.date_to.strftime("%d.%m.%Y") if getattr(news, "date_to", None) else "Не указана"
        )
        unik = getattr(news, "uniknumber", None)
        uniknumber_str = f"№{unik}" if unik else ""

        name_escaped = self._apply_russian_nbsp(html_lib.escape(self._normalize_text(getattr(news, "name", ""))))
        company_escaped = self._apply_russian_nbsp(html_lib.escape(self._normalize_text(getattr(news, "company", ""))))
        platform_escaped = html_lib.escape(self._normalize_text(getattr(news, "platform", "")))
        date_to_escaped = html_lib.escape(str(date_to_str))
        href_escaped = html_lib.escape(getattr(news, "href", "") or "")

        uniknumber_html = ""
        if uniknumber_str:
            uniknumber_escaped = html_lib.escape(uniknumber_str)
            uniknumber_html = f'<div class="item-details"><strong>Номер:</strong> {uniknumber_escaped}</div>'

        return f'''<div class="item news">
<span class="item-number">{index}</span>
<div class="item-content">
<div class="item-title">{name_escaped}</div>
<div class="item-details">
<span class="platform-badge">{platform_escaped}</span>
<span class="date-badge">📅 До {date_to_escaped}</span>
</div>
<div class="item-details">
<strong>Компания:</strong> {company_escaped}
</div>
{uniknumber_html}
<a href="{href_escaped}" class="item-link" target="_blank">Открыть новость →</a>
</div>
</div>'''

    def _load_template(self) -> str:
        try:
            if not self.template_path.exists():
                logger.warning("Шаблон %s не найден. Используется простой HTML.", self.template_path)
                return self._fallback_template()
            return self.template_path.read_text(encoding="utf-8")
        except OSError as e:
            logger.warning("Ошибка загрузки шаблона: %s", e)
            return self._fallback_template()

    def _fallback_template(self) -> str:
        return """<!DOCTYPE html>
<html lang="ru">
<head><meta charset="UTF-8"><title>Актуальные тендеры</title></head>
<body>
<h1>Актуальные тендеры и новости</h1>
<p>Дата: {{DATE}}</p>
<h2>Тендеры</h2>
{{TENDERS_SECTION}}
</body>
</html>"""

    def format_body(self, tenders: list[Any], news: list[Any]) -> str:
        template = self._load_template()

        tenders_by_category: dict[str, list[Any]] = {}
        for tender in tenders:
            categories_raw = (
                getattr(tender, "category", None)
                or getattr(tender, "_categories", None)
                or getattr(tender, "categories", None)
                or []
            )
            if isinstance(categories_raw, list) and categories_raw:
                category = str(categories_raw[0])
            elif isinstance(categories_raw, str) and categories_raw:
                category = categories_raw
            else:
                category = "Без категории"
            tenders_by_category.setdefault(category, []).append(tender)

        def _cat_priority(cat_name: str) -> int:
            if "Оценка" in cat_name:
                return 0
            if "Бизнес" in cat_name:
                return 1
            if "Маркетинг" in cat_name or "Исследование" in cat_name:
                return 2
            return 999

        sorted_categories = sorted(tenders_by_category.keys(), key=_cat_priority)

        tenders_html = ""
        global_index = 1
        if tenders:
            for category in sorted_categories:
                category_tenders = tenders_by_category[category]
                tenders_html += '<div class="category-section">'
                tenders_html += (
                    f'<div class="category-header">📂 {category} '
                    f'<span class="category-count">({len(category_tenders)})</span></div>'
                )
                for tender in category_tenders:
                    tenders_html += self._format_tender_html(tender, global_index)
                    global_index += 1
                tenders_html += "</div>"

        news_html = ""
        if news:
            for i, news_item in enumerate(news, 1):
                news_html += self._format_news_html(news_item, i)

        stats_html = ""
        if tenders or news:
            stats_html = '<div class="stats">'
            if tenders:
                stats_html += f'''<div class="stats-item">
<div class="stats-number">{len(tenders)}</div>
<div class="stats-label">Тендеров</div>
</div>'''
            if news:
                stats_html += f'''<div class="stats-item">
<div class="stats-number" style="color: #48bb78;">{len(news)}</div>
<div class="stats-label">Новостей</div>
</div>'''
            stats_html += "</div>"

        tenders_section = ""
        if tenders:
            tenders_section = f'''<div class="section">
<h2 class="section-title">🏛️ Тендеры</h2>
{tenders_html}
</div>'''

        news_section = ""
        if news:
            news_section = f'''<div class="section">
<h2 class="section-title news">📰 Новости</h2>
{news_html}
</div>'''

        empty_message = ""
        if not tenders and not news:
            empty_message = '''<div class="empty-message">
<p>Новых тендеров и новостей не найдено.</p>
</div>'''

        today_str = date.today().strftime("%d.%m.%Y")
        html_out = template.replace("{{DATE}}", today_str)
        html_out = html_out.replace("{{STATS_HTML}}", stats_html)
        html_out = html_out.replace("{{TENDERS_SECTION}}", tenders_section)
        html_out = html_out.replace("{{NEWS_SECTION}}", news_section)
        html_out = html_out.replace("{{EMPTY_MESSAGE}}", empty_message)
        return html_out


def tender_dict_to_namespace(t: dict[str, Any]) -> SimpleNamespace:
    return SimpleNamespace(
        platform=t.get("platform", ""),
        company=t.get("company", "Не указано"),
        name=t.get("name", ""),
        uniknumber=t.get("uniknumber"),
        href=(t.get("href") or "").strip(),
        price_display=t.get("price_display") or "Не указана",
        date_to_display=t.get("date_to_display"),
        date_to=t.get("date_to"),
        category=t.get("category"),
        _categories=t.get("_categories") or [],
    )


def html_to_plain(text_html: str) -> str:
    text = re.sub(r"<[^>]+>", "", text_html)
    text = re.sub(r"\s+", " ", text)
    text = text.replace("&nbsp;", " ")
    text = text.replace("&amp;", "&")
    text = text.replace("&lt;", "<")
    text = text.replace("&gt;", ">")
    return text.strip()
