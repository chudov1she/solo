"""
Парсер для площадки B2B Center
"""
import re
import logging
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from bs4 import BeautifulSoup
from playwright.async_api import Page

logger = logging.getLogger(__name__)


class B2BCenterParser:
    """Парсер для площадки B2B Center"""
    
    def __init__(self, browser_manager, black_list: List[str] = None, white_list: List[str] = None, days_back: int = 1):
        """
        Инициализация парсера B2B Center
        
        Args:
            browser_manager: Менеджер браузера
            black_list: Черный список ключевых слов
            white_list: Белый список ключевых слов
            days_back: Количество дней назад для парсинга (по умолчанию 1 - вчера и сегодня)
        """
        self.browser_manager = browser_manager
        self.black_list = [word.lower() for word in (black_list or [])]
        self.white_list = [word.lower() for word in (white_list or [])]
        self.days_back = days_back
        self.platform = "B2B Center"
        # Не ограничиваемся поиском только по слову "оценка":
        # тематический отбор далее делает pipeline regex/LLM.
        self.base_url = "https://www.b2b-center.ru/market/?searching=1&company_type=2&price_currency=0&date=1&trade=all&order_by=1"
    
    def _check_keywords(self, tender_data: Dict) -> bool:
        """
        Проверка тендера на соответствие ключевым словам
        
        Args:
            tender_data: Данные тендера
            
        Returns:
            bool: True если проходит фильтрацию
        """
        from ..filters.keyword_filter import KeywordFilter
        
        # Используем KeywordFilter для проверки
        filter_instance = KeywordFilter(self.black_list, self.white_list)
        return filter_instance.check(tender_data)
    
    def _parse_date(self, date_text: str) -> Optional[datetime]:
        """
        Парсинг даты из формата "DD.MM.YYYY"
        
        Args:
            date_text: Текст даты
            
        Returns:
            Optional[datetime]: Объект datetime или None
        """
        try:
            date_text = date_text.strip()
            # Парсим формат DD.MM.YYYY
            match = re.search(r'(\d{1,2})\.(\d{1,2})\.(\d{4})', date_text)
            if match:
                day, month, year = match.groups()
                return datetime(int(year), int(month), int(day))
        except Exception as e:
            logger.debug(f"Ошибка парсинга даты '{date_text}': {e}")
        
        return None
    
    def _parse_card(self, card) -> Optional[Dict]:
        """
        Парсинг одной карточки тендера
        
        Args:
            card: BeautifulSoup элемент карточки (tr)
            
        Returns:
            Optional[Dict]: Данные тендера или None если не подходит
        """
        try:
            tds = card.find_all("td")
            if len(tds) < 4:
                return None
            
            # Компания (td[1])
            company = tds[1].get_text().strip()
            if not company:
                company = "Не указано"
            
            # Название и ссылка (td[0])
            name_elem = tds[0]
            name_div = name_elem.find("div", {"class": "search-results-title-desc"})
            name = name_div.get_text().strip() if name_div else ""
            if not name:
                name = "Не указано"
            
            # Ссылка
            href = ""
            link_elem = name_elem.find("a")
            if link_elem:
                href_path = link_elem.get("href", "")
                if href_path:
                    if "rosatom.rts-tender" in href_path or href_path.startswith("http"):
                        href = href_path
                    else:
                        href = "https://www.b2b-center.ru/" + href_path.lstrip("/")
            
            # Уникальный номер - извлекаем все цифры из текста ссылки
            uniknumber = None
            if link_elem:
                link_text = link_elem.get_text().strip()
                numbers = re.findall(r'\d+', link_text)
                if numbers:
                    uniknumber = "".join(numbers)
            
            # Дата публикации (td[2]) - для фильтрации по days_back
            date_from_text = tds[2].get_text().strip()
            # Берем первую часть (дату до пробела)
            date_from_text = date_from_text.split()[0] if date_from_text.split() else ""
            date_from_obj = None
            
            if date_from_text:
                date_from_obj = self._parse_date(date_from_text)
            
            if not date_from_obj:
                logger.warning(f"Не удалось распарсить дату публикации: {date_from_text}")
                return None
            
            # Проверяем, входит ли дата публикации в диапазон days_back (только нижняя граница)
            # Будущие даты тоже учитываются
            today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
            date_from_limit = today - timedelta(days=self.days_back)
            
            # Если дата публикации раньше нижней границы, пропускаем
            if date_from_obj.date() < date_from_limit.date():
                logger.debug(f"Тендер '{name}' пропущен: дата публикации {date_from_obj.date()} раньше {date_from_limit.date()}")
                return None
            
            # Дата окончания (td[3])
            date_to_text = tds[3].get_text().strip()
            # Берем первую часть (дату до пробела)
            date_to_text = date_to_text.split()[0] if date_to_text.split() else ""
            date_to_obj = None
            date_to = None
            date_to_display = "Не указана"
            
            if date_to_text:
                date_to_obj = self._parse_date(date_to_text)
                if date_to_obj:
                    date_to = date_to_obj.strftime("%d.%m.%Y")
                    # Пробуем извлечь время из текста
                    time_match = re.search(r'(\d{2}):(\d{2})', tds[3].get_text().strip())
                    if time_match:
                        hour, minute = time_match.groups()
                        date_to_display = f"{date_to} {hour}:{minute}"
                    else:
                        date_to_display = date_to
            
            tender_data = {
                'platform': self.platform,
                'company': company,
                'name': name,
                'uniknumber': uniknumber,
                'href': href,
                'sum': None,  # Цены нет на этой площадке
                'price_display': "Не указана",
                'date_to': date_to,
                'date_to_display': date_to_display
            }
            
            return tender_data
        except Exception as e:
            logger.error(f"Ошибка парсинга карточки B2B Center: {e}")
            return None
    
    async def parse(self) -> List[Dict]:
        """
        Основной метод парсинга
        
        Returns:
            List[Dict]: Список распарсенных тендеров
        """
        logger.info("Запуск парсера B2B Center")
        
        page = await self.browser_manager.new_page()
        all_tenders = []
        
        try:
            page_num = 1
            max_pages = 30
            seen_hrefs: set[str] = set()
            while page_num <= max_pages:
                url = f"{self.base_url}&page={page_num}#search-result"
                logger.info(f"\n{'='*50}")
                logger.info(f"Обработка страницы {page_num}")
                logger.info(f"{'='*50}")
                logger.info(f"Переход на страницу: {url}")

                await page.goto(url, wait_until='domcontentloaded', timeout=60000)
                try:
                    await page.wait_for_selector('tbody', timeout=30000)
                except Exception as e:
                    logger.warning(f"Не удалось загрузить таблицу на странице {page_num}: {e}")
                    break

                html_content = await page.content()
                soup = BeautifulSoup(html_content, 'html.parser')
                tbody = soup.find("tbody")
                if not tbody:
                    logger.warning(f"Не найден tbody на странице {page_num}")
                    break

                cards = tbody.find_all("tr")
                logger.info(f"Найдено карточек на странице {page_num}: {len(cards)}")
                if not cards:
                    break

                added = 0
                for j, card in enumerate(cards, 1):
                    tender_data = self._parse_card(card)
                    if not tender_data:
                        continue
                    href = str(tender_data.get("href") or "").strip()
                    if href and href in seen_hrefs:
                        continue
                    if href:
                        seen_hrefs.add(href)
                    all_tenders.append(tender_data)
                    added += 1
                    logger.debug(f"  [{page_num}-{j}] Добавлен тендер: {tender_data.get('name')[:50]}...")

                if added == 0:
                    break
                page_num += 1
                await page.wait_for_timeout(800)
            
            logger.info(f"\n✓ Всего успешно распарсено тендеров: {len(all_tenders)}")
            return all_tenders
        finally:
            await page.close()
