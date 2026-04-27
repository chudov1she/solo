"""
Парсер для площадки АИС ГЗ (Электронный магазин)
"""
import re
import logging
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from bs4 import BeautifulSoup
from playwright.async_api import Page

logger = logging.getLogger(__name__)


class AisGzParser:
    """Парсер для площадки АИС ГЗ (Электронный магазин)"""
    
    def __init__(self, browser_manager, black_list: List[str] = None, white_list: List[str] = None, days_back: int = 1):
        """
        Инициализация парсера АИС ГЗ
        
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
        self.platform = "АИС ГЗ"
        self.base_url = "https://estore.gz-spb.ru/electronicshop/catalog/procedure/index/?q=%D1%81%D1%82%D0%BE%D0%B8%D0%BC%D0%BE%D1%81%D1%82%D0%B8&simple-search=%D0%9D%D0%B0%D0%B9%D1%82%D0%B8&page=1&limit=25&order=publication_date_time&dir=desc"
    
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
        Парсинг даты из формата "HH:MM DD.MM.YYYY" или "DD.MM.YYYY"
        
        Args:
            date_text: Текст даты
            
        Returns:
            Optional[datetime]: Объект datetime или None
        """
        try:
            date_text = date_text.strip()
            # Парсим формат HH:MM DD.MM.YYYY
            match = re.search(r'(\d{1,2}):(\d{2})\s+(\d{1,2})\.(\d{1,2})\.(\d{4})', date_text)
            if match:
                hour, minute, day, month, year = match.groups()
                return datetime(int(year), int(month), int(day), int(hour), int(minute))
            
            # Парсим формат DD.MM.YYYY (без времени)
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
            # Используем классы для более точного поиска
            # td.row-name - название и ссылка
            name_elem = card.find("td", {"class": "row-name"})
            if not name_elem:
                return None
            
            name = name_elem.get_text().strip()
            if not name:
                name = "Не указано"
            
            href = ""
            link_elem = name_elem.find("a")
            if link_elem:
                href_path = link_elem.get("href", "")
                if href_path:
                    if href_path.startswith("http"):
                        href = href_path
                    else:
                        href = "https://estore.gz-spb.ru/" + href_path.lstrip("/")
            
            # td.row-reestr_number - уникальный номер
            reestr_elem = card.find("td", {"class": "row-reestr_number"})
            uniknumber = reestr_elem.get_text().strip() if reestr_elem else None
            if not uniknumber:
                uniknumber = None
            
            # td.row-customer - компания
            customer_elem = card.find("td", {"class": "row-customer"})
            company = customer_elem.get_text().strip() if customer_elem else ""
            if not company:
                company = "Не указано"
            
            # td.row-publication_date_time - дата публикации (для фильтрации по days_back)
            pub_date_elem = card.find("td", {"class": "row-publication_date_time"})
            date_from_obj = None
            if pub_date_elem:
                date_from_text = pub_date_elem.get_text().strip()
                date_from_obj = self._parse_date(date_from_text)
            
            if not date_from_obj:
                logger.warning(f"Не удалось распарсить дату публикации")
                return None
            
            # Проверяем, входит ли дата публикации в диапазон days_back (только нижняя граница)
            # Будущие даты тоже учитываются
            today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
            date_from_limit = today - timedelta(days=self.days_back)
            
            # Если дата публикации раньше нижней границы, пропускаем
            if date_from_obj.date() < date_from_limit.date():
                logger.debug(f"Тендер '{name}' пропущен: дата публикации {date_from_obj.date()} раньше {date_from_limit.date()}")
                return None
            
            # td.row-offer_date_end - дата окончания подачи оферт
            offer_date_elem = card.find("td", {"class": "row-offer_date_end"})
            date_to_obj = None
            date_to = None
            date_to_display = "Не указана"
            
            if offer_date_elem:
                date_to_text = offer_date_elem.get_text().strip()
                date_to_obj = self._parse_date(date_to_text)
                if date_to_obj:
                    date_to = date_to_obj.strftime("%d.%m.%Y")
                    # Если есть время, добавляем его
                    time_match = re.search(r'(\d{1,2}):(\d{2})', date_to_text)
                    if time_match:
                        hour, minute = time_match.groups()
                        date_to_display = f"{date_to} {hour}:{minute}"
                    else:
                        date_to_display = date_to
            
            # td.row-max_sum - цена
            price_elem = card.find("td", {"class": "row-max_sum"})
            price = None
            price_text_display = "Не указана"
            if price_elem:
                price_text = price_elem.get_text().strip()
                if price_text:
                    # Удаляем все, кроме цифр, точек и запятых
                    price_clean = re.sub(r'[^\d,.]', '', price_text.replace(' ', '').replace('\xa0', ''))
                    # Заменяем запятую на точку для float конвертации
                    price_clean = price_clean.replace(',', '.')
                    try:
                        price = float(price_clean)
                        # Форматируем для отображения с разделителями тысяч
                        price_text_display = f"{int(price):,} руб.".replace(',', ' ')
                    except ValueError:
                        price_text_display = price_text
            
            tender_data = {
                'platform': self.platform,
                'company': company,
                'name': name,
                'uniknumber': uniknumber,
                'href': href,
                'sum': price,
                'price_display': price_text_display,
                'date_to': date_to,
                'date_to_display': date_to_display
            }
            
            return tender_data
        except Exception as e:
            logger.error(f"Ошибка парсинга карточки АИС ГЗ: {e}")
            return None
    
    async def parse(self) -> List[Dict]:
        """
        Основной метод парсинга
        
        Returns:
            List[Dict]: Список распарсенных тендеров
        """
        logger.info("Запуск парсера АИС ГЗ")
        
        page = await self.browser_manager.new_page()
        all_tenders = []
        
        try:
            logger.info(f"Переход на страницу: {self.base_url}")
            await page.goto(self.base_url, wait_until='domcontentloaded', timeout=60000)
            
            # Ждем немного после загрузки страницы
            await page.wait_for_timeout(3000)
            logger.info("✓ Ожидание загрузки страницы завершено")
            
            # Ждем загрузки таблицы процедур
            try:
                await page.wait_for_selector('table.mte-grid-table', timeout=30000)
                logger.info("✓ Таблица процедур загружена")
            except Exception as e:
                logger.warning(f"⚠ Не удалось загрузить таблицу процедур: {e}")
                return []
            
            # Получаем HTML
            html_content = await page.content()
            soup = BeautifulSoup(html_content, 'html.parser')
            
            # Находим таблицу процедур
            table = soup.find("table", {"class": "mte-grid-table"})
            if not table:
                logger.warning("Не найдена таблица процедур")
                return []
            
            tbody = table.find("tbody")
            if not tbody:
                logger.warning("Не найден tbody в таблице процедур")
                return []
            
            cards = tbody.find_all("tr")
            logger.info(f"Найдено карточек: {len(cards)}")
            
            if not cards:
                return []
            
            # Проверяем первую карточку - если её дата публикации раньше нужного диапазона,
            # то нет смысла парсить остальные (список отсортирован от новых к старым)
            first_card_pub_date_elem = cards[0].find("td", {"class": "row-publication_date_time"})
            if first_card_pub_date_elem:
                first_date_text = first_card_pub_date_elem.get_text().strip()
                first_date_obj = self._parse_date(first_date_text)
                
                if first_date_obj:
                    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
                    date_from_limit = today - timedelta(days=self.days_back)
                    
                    if first_date_obj.date() < date_from_limit.date():
                        logger.info(f"  Первая карточка имеет дату {first_date_obj.date()}, что раньше {date_from_limit.date()}. Пропускаем страницу.")
                        return []
            
            for i, card in enumerate(cards, 1):
                tender_data = self._parse_card(card)
                if tender_data:
                    all_tenders.append(tender_data)
                    logger.debug(f"  [{i}] Добавлен тендер: {tender_data.get('name')[:50]}...")
                else:
                    # Если карточка не прошла фильтрацию по дате, остальные тоже не пройдут
                    # (список отсортирован от новых к старым)
                    if i == 1:
                        # Первая карточка не прошла - пропускаем остальные
                        logger.info(f"  Первая карточка не прошла фильтрацию. Пропускаем остальные.")
                        break
            
            logger.info(f"\n✓ Всего успешно распарсено тендеров: {len(all_tenders)}")
            return all_tenders
        finally:
            await page.close()
