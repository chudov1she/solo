"""
Парсер для площадки ТЭК торг
"""
import re
import math
import logging
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from bs4 import BeautifulSoup
from playwright.async_api import Page

logger = logging.getLogger(__name__)


class TekTorgParser:
    """Парсер для площадки ТЭК торг"""
    
    def __init__(self, browser_manager, black_list: List[str] = None, white_list: List[str] = None, days_back: int = 7):
        """
        Инициализация парсера ТЭК торг
        
        Args:
            browser_manager: Менеджер браузера
            black_list: Черный список ключевых слов
            white_list: Белый список ключевых слов
            days_back: Количество дней назад для парсинга (по умолчанию 7)
        """
        self.browser_manager = browser_manager
        self.black_list = [word.lower() for word in (black_list or [])]
        self.white_list = [word.lower() for word in (white_list or [])]
        self.days_back = days_back
        self.platform = "ТЭК торг"
        self.base_url = "https://www.tektorg.ru/procedures"

    @staticmethod
    def _is_noise_title(value: str) -> bool:
        text = (value or "").strip().lower()
        if not text:
            return True
        noise = (
            "узнать стоимость участия",
            "подробнее",
            "смотреть",
        )
        return any(n in text for n in noise)

    @staticmethod
    def _is_primary_tender_href(href: str) -> bool:
        """
        Основная ссылка карточки тендера: без hash-фрагмента (CTA обычно ведет на ...#lots).
        """
        if not href:
            return False
        low = href.lower()
        if "/market/procedures/" not in low and "/procedures/" not in low:
            return False
        return "#" not in low

    def _extract_title_and_href(self, card) -> tuple[str, str]:
        """
        Выбирает корректный title:
        1) приоритет — ссылка перед блоком "Организатор" (по структуре карточки),
        2) затем первая «основная» ссылка процедуры (без #lots),
        3) затем fallback на любую ссылку процедуры с не-шумным текстом.
        """
        links = card.find_all("a", href=re.compile(r'/market/procedures/|/procedures/'))
        fallback_name = ""
        fallback_href = ""

        # Первый проход: название обычно находится перед блоком "Организатор".
        organizer_labels = card.find_all(string=re.compile(r"Организатор", re.IGNORECASE))
        if organizer_labels:
            organizer_label = organizer_labels[0]
            prev_links = organizer_label.find_all_previous(
                "a",
                href=re.compile(r"/market/procedures/|/procedures/"),
                limit=10,
            )
            for link in prev_links:
                if link not in links:
                    continue
                href = link.get("href", "")
                raw_name = link.get_text().strip()
                if not self._is_primary_tender_href(href):
                    continue
                if not href.startswith("http"):
                    href = f"https://www.tektorg.ru{href}"
                if raw_name and not self._is_noise_title(raw_name):
                    return raw_name, href
                if not fallback_href and href:
                    fallback_href = href

        # Второй проход: основные ссылки карточки (без #lots), в DOM-порядке.
        for link in links:
            href = link.get("href", "")
            raw_name = link.get_text().strip()
            if not self._is_primary_tender_href(href):
                continue
            if not href.startswith("http"):
                href = f"https://www.tektorg.ru{href}"
            if not fallback_href and href:
                fallback_href = href
            if self._is_noise_title(raw_name):
                continue
            return raw_name, href

        # Третий проход: fallback для нестандартной вёрстки.
        for link in links:
            href = link.get("href", "")
            if href and not href.startswith("http"):
                href = f"https://www.tektorg.ru{href}"
            raw_name = link.get_text().strip()
            # Для fallback сохраняем только ссылку. Имя не берем, чтобы не протащить CTA.
            if not fallback_href and href:
                fallback_href = href
            if self._is_noise_title(raw_name):
                continue
            return raw_name, href
        # Если название так и не найдено, возвращаем техническое placeholder-имя,
        # но карточку не теряем: дальше поля (даты/цена/организатор) все равно полезны.
        if fallback_href:
            return "Название не извлечено", fallback_href
        return fallback_name, fallback_href

    async def _auto_scroll_page(self, page: Page, max_steps: int = 14, pause_ms: int = 700) -> None:
        """
        Скроллит страницу вниз, чтобы подгрузились ленивые блоки карточек/заголовков.
        Останавливается раньше, если высота страницы перестает расти.
        """
        stable_steps = 0
        last_height = await page.evaluate("() => document.body.scrollHeight")

        for _ in range(max_steps):
            await page.evaluate("() => window.scrollTo(0, document.body.scrollHeight)")
            await page.wait_for_timeout(pause_ms)

            new_height = await page.evaluate("() => document.body.scrollHeight")
            if new_height <= last_height:
                stable_steps += 1
                if stable_steps >= 2:
                    break
            else:
                stable_steps = 0
                last_height = new_height

    def _pick_best_card_container(self, start_node):
        """
        Поднимается вверх от узла "Начальная цена" и выбирает наиболее полный контейнер карточки:
        приоритет контейнеру с "Организатор"/"Дата публикации", иначе fallback на контейнер со ссылкой.
        """
        candidate_with_link = None
        candidate_with_meta = None

        node = start_node
        while node and getattr(node, "name", None) != "body":
            has_link = bool(node.find("a", href=re.compile(r"/market/procedures/|/procedures/")))
            if has_link and candidate_with_link is None:
                candidate_with_link = node

            text = node.get_text(" ", strip=True) if hasattr(node, "get_text") else ""
            has_meta = ("Организатор" in text) or ("Дата публикации" in text)
            if has_link and has_meta:
                candidate_with_meta = node
                break

            node = node.parent

        return candidate_with_meta or candidate_with_link
    
    def _check_keywords(self, tender_data: Dict) -> bool:
        """
        Проверка тендера на соответствие ключевым словам
        
        Args:
            tender_data: Данные тендера
            
        Returns:
            bool: True если проходит фильтрацию
        """
        from ..filters.keyword_filter import KeywordFilter
        keyword_filter = KeywordFilter(self.black_list, self.white_list)
        return keyword_filter.check(tender_data)
    
    def _is_date_relevant(self, pub_date_str: Optional[str]) -> bool:
        """
        Проверка, входит ли дата публикации в диапазон days_back (вчера и сегодня при days_back=1).
        Учитываются пропущенные вчерашние тендеры.
        
        Args:
            pub_date_str: Дата в формате "DD.MM.YYYY" или None
            
        Returns:
            bool: True если дата >= (сегодня - days_back) или None, False если старше
        """
        if not pub_date_str:
            # Если дата не указана, считаем карточку актуальной (продолжаем парсинг)
            return True
        
        try:
            # Парсим дату из строки "DD.MM.YYYY"
            pub_date = datetime.strptime(pub_date_str, "%d.%m.%Y").date()
            today = datetime.now().date()
            date_from_limit = today - timedelta(days=self.days_back)
            
            # Дата актуальна, если не раньше нижней границы (вчера при days_back=1)
            is_relevant = pub_date >= date_from_limit
            logger.debug(f"Проверка даты: {pub_date_str} | Граница: {date_from_limit.strftime('%d.%m.%Y')} | Актуальна: {is_relevant}")
            
            return is_relevant
        except (ValueError, AttributeError) as e:
            # Если не удалось распарсить дату, считаем карточку актуальной
            logger.warning(f"Не удалось распарсить дату '{pub_date_str}': {e}. Считаем актуальной.")
            return True
    
    def _get_urls(self) -> List[str]:
        """
        Генерация URL для парсинга на основе дат
        
        Returns:
            List[str]: Список URL (пока один URL для первой страницы)
        """
        # Вычисляем даты
        # days_back - количество дней назад:
        #   0 = только сегодня
        #   1 = вчера и сегодня
        #   7 = последние 7 дней включая сегодня
        today = datetime.now()
        date_from = today - timedelta(days=self.days_back)
        date_to = today
        
        # Форматируем даты в DD.MM.YYYY
        date_from_str = date_from.strftime("%d.%m.%Y")
        date_to_str = date_to.strftime("%d.%m.%Y")
        
        # Формируем URL для первой страницы
        # status%5B%5D=%D0%9F%D1%80%D0%B8%D1%91%D0%BC+%D0%B7%D0%B0%D1%8F%D0%B2%D0%BE%D0%BA - это URL-encoded "status[]=Приём заявок"
        url = (
            f"{self.base_url}?"
            f"status%5B%5D=%D0%9F%D1%80%D0%B8%D1%91%D0%BC+%D0%B7%D0%B0%D1%8F%D0%B2%D0%BE%D0%BA"
            # f"&datePublished_start={date_from_str}"
            # f"&datePublished_end={date_to_str}"
            f"&sumPrice_start=50+000"
            f"&sort=datePublished_desc"
        )
        
        return [url]
    
    def _parse_card(self, card) -> Dict:
        """
        Парсинг одной карточки тендера
        
        Args:
            card: BeautifulSoup элемент карточки
            
        Returns:
            Dict: Данные тендера
        """
        tender_data = {}
        tender_data['platform'] = self.platform
        
        # Номер тендера - ищем span с текстом, содержащим "№" и число
        number = ""
        all_spans = card.find_all("span")
        for span in all_spans:
            span_text = span.get_text().strip()
            if '№' in span_text:
                cleaned = re.sub(r'[^\d№]', '', span_text)
                number_match = re.search(r'№(\d+)', cleaned)
                if number_match:
                    number = number_match.group(1)
                    break
        tender_data['uniknumber'] = number
        
        # Название и ссылка - выбираем осмысленный заголовок, а не CTA "Узнать стоимость участия".
        name, href = self._extract_title_and_href(card)
        tender_data['name'] = name
        tender_data['href'] = href
        
        # Организатор - ищем текст "Организатор" и следующий за ним div
        company = "Не указано"
        organizer_labels = card.find_all(string=re.compile(r'Организатор', re.IGNORECASE))
        if organizer_labels:
            organizer_label = organizer_labels[0]
            parent_div = organizer_label.find_parent("div")
            if parent_div:
                next_div = parent_div.find_next_sibling("div")
                if next_div:
                    company = next_div.get_text().strip()
                else:
                    if parent_div.parent:
                        all_divs = parent_div.parent.find_all("div", recursive=False)
                        found_label = False
                        for div in all_divs:
                            if found_label:
                                company = div.get_text().strip()
                                break
                            if organizer_label in div.stripped_strings:
                                found_label = True
        tender_data['company'] = company
        
        # Начальная цена - ищем текст "Начальная цена" и следующий div
        price_text = ""
        price_value = None
        price_labels_in_card = card.find_all(string=re.compile(r'Начальная цена', re.IGNORECASE))
        if price_labels_in_card:
            price_label_elem = price_labels_in_card[0]
            price_parent = price_label_elem.find_parent("div")
            if price_parent:
                price_div = price_parent.find_next_sibling("div")
                if price_div:
                    price_text = price_div.get_text().strip()
                else:
                    if price_parent.parent:
                        all_divs = price_parent.parent.find_all("div", recursive=False)
                        found_label = False
                        for div in all_divs:
                            if found_label:
                                price_text = div.get_text().strip()
                                break
                            if price_label_elem in div.stripped_strings:
                                found_label = True
                
                if price_text:
                    # Парсим цену (убираем неразрывные пробелы и символ валюты)
                    price_clean = re.sub(r'[^\d]', '', price_text.replace('\xa0', '').replace(' ', ''))
                    try:
                        price_value = float(price_clean)
                    except:
                        pass
        
        tender_data['sum'] = price_value
        tender_data['price_display'] = price_text if price_text else "Не указана"
        
        # Дата публикации и дата окончания приема заявок
        # Структура HTML:
        # <div class="sc-6c01eeae-18 kxxgLZ">
        #   <div class="sc-6c01eeae-9 jiywsu">Дата публикации</div>
        #   <time datetime="2026-01-24T12:04:41+03:00">...</time>
        # </div>
        pub_date = None
        pub_date_display = ""
        end_date = None
        end_date_display = ""
        
        # Ищем все текстовые узлы с "Дата публикации" или "Дата окончания приема заявок"
        date_labels = card.find_all(string=re.compile(r'Дата (публикации|окончания приема заявок)', re.IGNORECASE))
        
        for label_text in date_labels:
            # Находим родительский div, который содержит этот текст
            # Поднимаемся вверх, пока не найдем div, который содержит time
            current = label_text.parent
            time_elem = None
            
            # Ищем в родительских элементах
            while current and current.name != 'body':
                time_elem = current.find("time")
                if time_elem:
                    break
                current = current.parent
            
            if time_elem:
                datetime_attr = time_elem.get("datetime", "")
                if datetime_attr:
                    try:
                        dt_obj = datetime.fromisoformat(datetime_attr.replace('+03:00', '+03:00'))
                        date_str = dt_obj.strftime("%d.%m.%Y")
                        date_display = dt_obj.strftime("%d.%m.%Y %H:%M")
                        
                        # Определяем, какая это дата по тексту метки
                        label_text_clean = label_text.strip()
                        if re.search(r'публикации', label_text_clean, re.IGNORECASE):
                            if not pub_date:  # Сохраняем только если еще не нашли
                                pub_date = date_str
                                pub_date_display = date_display
                                logger.debug(f"Найдена дата публикации: {date_display} (datetime: {datetime_attr})")
                        elif re.search(r'окончания приема заявок', label_text_clean, re.IGNORECASE):
                            if not end_date:  # Сохраняем только если еще не нашли
                                end_date = date_str
                                end_date_display = date_display
                                logger.debug(f"Найдена дата окончания приема заявок: {date_display} (datetime: {datetime_attr})")
                    except Exception as e:
                        logger.warning(f"Ошибка парсинга даты: {e}, datetime: {datetime_attr}, label: {label_text.strip()}")
        
        # Если не нашли через новый метод, пробуем старый метод как fallback
        if not pub_date or not end_date:
            pub_times = card.find_all("time")
            for time_elem in pub_times:
                if not pub_date:
                    prev_elements = time_elem.find_all_previous(string=re.compile(r'Дата публикации', re.IGNORECASE), limit=10)
                    if prev_elements:
                        pub_datetime = time_elem.get("datetime", "")
                        if pub_datetime:
                            try:
                                dt_obj = datetime.fromisoformat(pub_datetime.replace('+03:00', '+03:00'))
                                pub_date = dt_obj.strftime("%d.%m.%Y")
                                pub_date_display = dt_obj.strftime("%d.%m.%Y %H:%M")
                            except:
                                pass
                
                if not end_date:
                    prev_elements = time_elem.find_all_previous(string=re.compile(r'Дата окончания приема заявок', re.IGNORECASE), limit=10)
                    if prev_elements:
                        end_datetime = time_elem.get("datetime", "")
                        if end_datetime:
                            try:
                                dt_obj = datetime.fromisoformat(end_datetime.replace('+03:00', '+03:00'))
                                end_date = dt_obj.strftime("%d.%m.%Y")
                                end_date_display = dt_obj.strftime("%d.%m.%Y %H:%M")
                                logger.debug(f"Найдена дата окончания приема заявок (fallback): {end_date_display}")
                            except Exception as e:
                                logger.warning(f"Ошибка парсинга даты окончания приема заявок (fallback): {e}")
        
        # Если дата окончания не найдена, логируем это
        if not end_date:
            logger.debug(f"Дата окончания приема заявок не найдена для тендера: {tender_data.get('name', 'Без названия')[:50]}")
        
        tender_data['date_published'] = pub_date
        tender_data['date_published_display'] = pub_date_display if pub_date_display else "Не указана"
        tender_data['date_to'] = end_date
        tender_data['date_to_display'] = end_date_display if end_date_display else "Не указана"
        
        # Логируем сохраненные даты для отладки
        logger.debug(f"Сохранены даты для тендера '{tender_data.get('name', '')[:50]}...': "
                    f"публикация={pub_date} ({pub_date_display}), "
                    f"окончание={end_date} ({end_date_display})")
        
        return tender_data
    
    def _extract_tenders_count(self, html_content: str) -> Optional[int]:
        """
        Извлекает количество найденных закупок из HTML
        
        Args:
            html_content: HTML содержимое страницы
            
        Returns:
            int: Количество закупок или None
        """
        soup = BeautifulSoup(html_content, 'html.parser')
        
        # Ищем span с текстом "закупок найдено"
        count_spans = soup.find_all("span", string=re.compile(r'закупок найдено|закупок найдено', re.IGNORECASE))
        if count_spans:
            count_text = count_spans[0].get_text().strip()
            count_match = re.search(r'(\d+)', count_text)
            if count_match:
                return int(count_match.group(1))
        
        # Если не нашли через span, ищем через h1 "Поиск тендеров, закупок и торгов"
        h1_elem = soup.find("h1", string=re.compile(r'Поиск тендеров, закупок и торгов', re.IGNORECASE))
        if h1_elem:
            parent = h1_elem.find_parent("div")
            if parent:
                span_elem = parent.find("span")
                if span_elem:
                    span_text = span_elem.get_text().strip()
                    count_match = re.search(r'(\d+)', span_text)
                    if count_match:
                        return int(count_match.group(1))
        
        return None

    async def _switch_to_table_view(self, page: Page) -> None:
        """
        Переключает вид выдачи на табличный (если кнопка доступна).
        """
        try:
            table_toggle = "div[title='Табличный вид']"
            await page.wait_for_selector(table_toggle, timeout=10000)
            await page.click(table_toggle)
            await page.wait_for_timeout(1200)
            logger.info("Переключили выдачу в табличный вид")
        except Exception as e:
            logger.warning(f"Не удалось переключить на табличный вид: {e}")

    @staticmethod
    def _extract_title_from_table_link(link) -> str:
        """
        В табличном виде текст ссылки часто склеен (номер+статус+секция+название).
        Берем наиболее правый "осмысленный" фрагмент как название закупки.
        """
        parts = [p.strip() for p in link.stripped_strings if p and p.strip()]
        if not parts:
            return ""

        skip = {
            "Приём заявок",
            "Прием заявок",
            "Интернет-магазин",
            "223-ФЗ и Коммерческие закупки",
            "44-ФЗ",
        }

        for part in reversed(parts):
            if part in skip:
                continue
            if part.startswith("№"):
                continue
            return part
        return parts[-1]

    @staticmethod
    def _extract_dates_from_text(value: str) -> tuple[Optional[str], str]:
        """
        Возвращает (YYYY-MM-DD, display DD.MM.YYYY HH:MM?) из текста ячейки даты.
        """
        txt = " ".join((value or "").split())
        m = re.search(r"(\d{2}\.\d{2}\.\d{4})(?:\s*(\d{2}:\d{2}))?", txt)
        if not m:
            return None, ""
        date_part = m.group(1)
        time_part = m.group(2)
        display = f"{date_part} {time_part}" if time_part else date_part
        try:
            dt = datetime.strptime(date_part, "%d.%m.%Y")
            return dt.strftime("%Y-%m-%d"), display
        except Exception:
            return None, display

    def _parse_table_tenders(self, soup: BeautifulSoup) -> list[Dict]:
        """
        Парсинг табличного вида ТЭК ТОРГ.
        Каждая закупка занимает 2 строки: заголовок (ссылка) + детали.
        """
        table = soup.find("table")
        if not table:
            return []
        tbody = table.find("tbody")
        if not tbody:
            return []

        rows = tbody.find_all("tr", recursive=False)
        if not rows:
            return []

        tenders: list[Dict] = []
        i = 0
        while i < len(rows):
            head_row = rows[i]
            head_link = head_row.find("a", href=re.compile(r"/market/procedures/|/procedures/"))
            if not head_link:
                i += 1
                continue

            href = head_link.get("href", "")
            if href and not href.startswith("http"):
                href = f"https://www.tektorg.ru{href}"
            if not href:
                i += 1
                continue

            # Никогда не используем #lots как основную ссылку закупки.
            if "#" in href:
                href = href.split("#", 1)[0]

            raw_title = self._extract_title_from_table_link(head_link)
            if self._is_noise_title(raw_title):
                raw_title = ""

            head_text = " ".join(head_row.get_text(" ", strip=True).split())
            num_match = re.search(r"№\s*([A-Za-zА-Яа-я0-9\-_/]+)", head_text)
            uniknumber = num_match.group(1) if num_match else ""

            detail_row = rows[i + 1] if i + 1 < len(rows) else None
            detail_cells = detail_row.find_all("td", recursive=False) if detail_row else []

            company = "Не указано"
            date_published = None
            date_published_display = "Не указана"
            date_to = None
            date_to_display = "Не указана"
            price_text = "Не указана"
            price_value = None

            if len(detail_cells) >= 4:
                company = detail_cells[0].get_text(" ", strip=True) or "Не указано"

                pub_iso, pub_display = self._extract_dates_from_text(detail_cells[1].get_text(" ", strip=True))
                if pub_iso:
                    date_published = pub_iso
                if pub_display:
                    date_published_display = pub_display

                end_iso, end_display = self._extract_dates_from_text(detail_cells[2].get_text(" ", strip=True))
                if end_iso:
                    date_to = end_iso
                if end_display:
                    date_to_display = end_display

                price_text = detail_cells[3].get_text(" ", strip=True) or "Не указана"
                price_clean = re.sub(r"[^\d]", "", price_text.replace("\xa0", " ").replace(" ", ""))
                if price_clean:
                    try:
                        price_value = float(price_clean)
                    except Exception:
                        price_value = None

            # Если в табличном ряду не удалось достать title, не теряем запись.
            title = raw_title or "Название не извлечено"

            tenders.append(
                {
                    "platform": self.platform,
                    "uniknumber": uniknumber,
                    "name": title,
                    "href": href,
                    "company": company,
                    "sum": price_value,
                    "price_display": price_text,
                    "date_published": date_published,
                    "date_published_display": date_published_display,
                    "date_to": date_to,
                    "date_to_display": date_to_display,
                }
            )

            # Если есть detail-строка — перескакиваем обе строки.
            i += 2 if detail_row else 1

        return tenders
    
    async def parse(self) -> List[Dict]:
        """
        Основной метод парсинга
        
        Returns:
            List[Dict]: Список найденных тендеров
        """
        logger.info("Запуск парсера ТЭК торг")
        
        # Выводим информацию о диапазоне дат для отладки (вчера и сегодня при days_back=1)
        today = datetime.now().date()
        date_from_limit = today - timedelta(days=self.days_back)
        logger.info(f"Текущая дата: {today.strftime('%d.%m.%Y')} | Диапазон: с {date_from_limit.strftime('%d.%m.%Y')} (days_back={self.days_back})")
        
        urls = self._get_urls()
        first_url = urls[0]
        
        page = await self.browser_manager.new_page()
        
        try:
            # Переход на первую страницу
            logger.info(f"Переход на первую страницу: {first_url}")
            await page.goto(first_url, wait_until='domcontentloaded', timeout=60000)
            await self._switch_to_table_view(page)
            
            # Ждем появления карточек
            logger.info("Ожидание появления карточек...")
            try:
                await page.wait_for_function(
                    'document.body.innerText.includes("Начальная цена")',
                    timeout=30000
                )
                logger.info("✓ Карточки появились в DOM")
            except Exception as e:
                logger.warning(f"⚠ Карточки не появились: {e}")
            
            # Ждем немного для загрузки
            await page.wait_for_timeout(2000)
            await self._auto_scroll_page(page)
            
            # Получаем HTML и определяем количество страниц
            html_content = await page.content()
            soup = BeautifulSoup(html_content, 'html.parser')
            
            # Ищем количество найденных закупок
            tenders_count = self._extract_tenders_count(html_content)
            
            if tenders_count is not None:
                logger.info(f"Найдено закупок: {tenders_count}")
                # Вычисляем количество страниц (15 карточек на странице)
                cards_per_page = 15
                total_pages = math.ceil(tenders_count / cards_per_page)
                logger.info(f"Всего страниц: {total_pages} (по {cards_per_page} карточек на странице)")
            else:
                logger.warning("Количество закупок не найдено, обрабатываем только первую страницу")
                total_pages = 1
            
            # Собираем все карточки со всех страниц
            all_tenders = []
            
            for page_num in range(1, total_pages + 1):
                logger.info(f"\n{'='*50}")
                logger.info(f"Обработка страницы {page_num} из {total_pages}")
                logger.info(f"{'='*50}")
                
                # Если это не первая страница, переходим на неё
                if page_num > 1:
                    page_url = f"{first_url}&page={page_num}"
                    logger.info(f"Переход на страницу {page_num}: {page_url}")
                    await page.goto(page_url, wait_until='domcontentloaded', timeout=60000)
                    await self._switch_to_table_view(page)
                    
                    # Ждем появления карточек
                    logger.info("Ожидание появления карточек...")
                    try:
                        await page.wait_for_function(
                            'document.body.innerText.includes("Начальная цена")',
                            timeout=30000
                        )
                        logger.info("✓ Карточки появились в DOM")
                    except Exception as e:
                        logger.warning(f"⚠ Карточки не появились: {e}")
                    
                    # Ждем немного для загрузки
                    await page.wait_for_timeout(2000)
                    await self._auto_scroll_page(page)
                    
                    # Обновляем HTML
                    html_content = await page.content()
                    soup = BeautifulSoup(html_content, 'html.parser')
                
                # Сначала пытаемся парсить табличный вид.
                table_tenders = self._parse_table_tenders(soup)
                if table_tenders:
                    logger.info(f"Найдено строк в табличном виде: {len(table_tenders)}")
                    stop_on_old = False
                    for tender_data in table_tenders:
                        pub_date = tender_data.get("date_published_display") or tender_data.get("date_published")
                        if pub_date and not self._is_date_relevant(pub_date.split(" ")[0]):
                            logger.info(f"  ⚠ Таблица: обнаружена старая дата {pub_date}. Остановка парсинга.")
                            stop_on_old = True
                            break
                        all_tenders.append(tender_data)
                    if stop_on_old:
                        break
                    continue

                # Ищем все элементы с текстом "Начальная цена" на текущей странице (fallback: карточки)
                price_labels = soup.find_all(string=re.compile(r'Начальная цена', re.IGNORECASE))
                logger.info(f"Найдено элементов с текстом 'Начальная цена' на странице {page_num}: {len(price_labels)}")
                
                page_cards = []
                page_card_hrefs: set[str] = set()
                for price_label in price_labels:
                    container = self._pick_best_card_container(price_label.parent)
                    if not container:
                        continue

                    # Дедупликация по "основной" ссылке карточки (без #lots).
                    _, normalized_href = self._extract_title_and_href(container)
                    if not normalized_href:
                        continue
                    if normalized_href in page_card_hrefs:
                        continue
                    page_card_hrefs.add(normalized_href)
                    page_cards.append(container)
                
                logger.info(f"Найдено карточек на странице {page_num}: {len(page_cards)}")
                
                # Парсим карточки на текущей странице
                # Карточки отсортированы по дате публикации (новые первыми),
                # поэтому если встретили карточку с датой не сегодня и не завтра, останавливаемся
                for idx, card in enumerate(page_cards, 1):
                    try:
                        tender_data = self._parse_card(card)
                        
                        pub_date = tender_data.get('date_published')
                        tender_name = tender_data.get('name', 'Без названия')[:60]

                        # Выводим информацию о карточке
                        logger.info(f"  Карточка {idx}/{len(page_cards)}: дата={pub_date}, название={tender_name}...")
                        
                        # Проверяем дату публикации
                        if self._is_date_relevant(pub_date):
                            # Сохраняем только актуальные карточки
                            all_tenders.append(tender_data)
                            logger.info(f"  ✓ Карточка сохранена (дата: {pub_date})")
                        else:
                            # Если дата не актуальна (не сегодня и не завтра) и не None,
                            # останавливаем парсинг, так как карточки отсортированы по дате
                            if pub_date is not None:
                                logger.info(f"  ⚠ Обнаружена карточка с датой {pub_date}. Остановка парсинга.")
                                logger.info(f"Парсинг остановлен на странице {page_num}, карточка {idx}")
                                # Прерываем цикл по карточкам на странице
                                break
                            else:
                                # Если дата None, пропускаем, но не останавливаем парсинг
                                logger.info(f"  ⚠ Карточка пропущена (дата не указана)")
                    except Exception as e:
                        logger.error(f"Ошибка при парсинге карточки {idx}: {e}")
                        continue
                else:
                    # Если цикл завершился без break, переходим к следующей странице
                    continue
                
                # Если дошли сюда, значит был break - останавливаем парсинг всех страниц
                break
            
            # Выводим все сохраненные карточки
            logger.info(f"\n{'='*50}")
            logger.info(f"СОХРАНЕННЫЕ КАРТОЧКИ (всего: {len(all_tenders)}):")
            logger.info(f"{'='*50}")
            for idx, tender in enumerate(all_tenders, 1):
                pub_date = tender.get('date_published', 'Не указана')
                name = tender.get('name', 'Без названия')[:80]
                logger.info(f"{idx}. Дата: {pub_date} | {name}")
            logger.info(f"{'='*50}\n")
            
            logger.info(f"\n✓ Всего успешно распарсено карточек: {len(all_tenders)}")
            return all_tenders
            
        finally:
            await page.close()
