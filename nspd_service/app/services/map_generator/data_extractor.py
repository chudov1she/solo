from __future__ import annotations

import logging
import os

from app.services.task_runtime_types import RealEstateObject

logger = logging.getLogger(__name__)


class MapDataExtractor:
    def __init__(self, page):
        self._page = page

    async def extract_object_data(self, cadastral_number: str) -> RealEstateObject | None:
        try:
            tab_timeout = int(os.getenv("MAP_TABPANEL_SELECTOR_TIMEOUT_MS", "60000"))
            logger.info("[map.data] wait tabpanel timeout_ms=%s", tab_timeout)
            await self._page.wait_for_selector(
                "#tabpanel-info, div[role='tabpanel']",
                timeout=tab_timeout,
            )
            await self._page.wait_for_timeout(2000)
            logger.info("[map.data] evaluate info DOM cadastral=%s", cadastral_number)
            data = await self._page.evaluate(
                """
                () => {
                    const infoContainer = document.querySelector('#tabpanel-info, div[role="tabpanel"][aria-labelledby*="tab-info"]');
                    if (!infoContainer) return null;
                    const result = {};
                    const infoContainers = infoContainer.querySelectorAll('.info-container');
                    infoContainers.forEach((container) => {
                        const labelElement = container.querySelector('m-typography[text], m-typography');
                        const valueElement = container.querySelector('m-string-item[text], m-string-item, m-typography[text]');
                        if (!labelElement) return;
                        let label = labelElement.getAttribute('text') || labelElement.textContent?.trim();
                        let value = valueElement?.getAttribute('text') || valueElement?.textContent?.trim();
                        if (!value && labelElement.nextElementSibling) {
                            const nextEl = labelElement.nextElementSibling;
                            value = nextEl.getAttribute('text') || nextEl.textContent?.trim();
                        }
                        if (label && value && value !== label) {
                            result[label] = value;
                        }
                    });
                    return result;
                }
                """
            )
            if not data:
                logger.info("[map.data] no key/value pairs extracted")
                return None
            logger.info("[map.data] parsed keys count=%s", len(data))
            return self._parse_map_data(cadastral_number, data)
        except Exception as exc:
            logger.warning("[map.data] extract failed: %s", exc)
            return None

    def _parse_map_data(self, cadastral_number: str, data: dict) -> RealEstateObject:
        def get_value(keys: list[str]) -> str | None:
            for key in keys:
                if key in data:
                    val = str(data[key]).strip()
                    if val and val != "-":
                        return val
            return None

        def parse_num(raw: str | None) -> float | None:
            if not raw:
                return None
            cleaned = raw.replace("кв. м", "").replace("кв.м", "").replace("руб.", "").replace("руб", "").strip()
            cleaned = cleaned.replace(",", ".").replace(" ", "")
            try:
                return float(cleaned)
            except Exception:
                return None

        object_type = get_value(["Вид объекта недвижимости", "Вид объекта"])
        area = parse_num(get_value(["Площадь уточненная", "Площадь", "Площадь декларированная"]))
        address = get_value(["Адрес"])
        category = get_value(["Категория земель", "Категория"])
        permitted_use = get_value(["Вид разрешенного использования", "Разрешенное использование"])
        cadastral_value = parse_num(get_value(["Кадастровая стоимость"]))
        status = get_value(["Статус"])
        rights = get_value(["Форма собственности"])
        date_assigned = get_value(["Дата присвоения"])
        return RealEstateObject(
            cadastral_number=cadastral_number,
            object_type=object_type,
            address=address,
            area=area,
            category=category,
            permitted_use=permitted_use,
            cadastral_value=cadastral_value,
            rights=rights,
            status=status,
            date_assigned=date_assigned,
        )
