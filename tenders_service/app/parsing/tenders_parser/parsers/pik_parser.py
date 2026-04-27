"""
Парсер для площадки ПИК
"""
import re
import logging
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from bs4 import BeautifulSoup
from playwright.async_api import Page

from ..utils.date_utils import MONTHS

logger = logging.getLogger(__name__)


class PikParser:
    """Парсер для площадки ПИК"""
    
    def __init__(self, browser_manager, black_list: List[str] = None, white_list: List[str] = None, days_back: int = 1):
        """
        Инициализация парсера ПИК
        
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
        self.platform = "ПИК"
        self.base_url = "https://tender.pik-comfort.ru/tenders"
    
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
        if not date_text:
            return None
        
        date_text = date_text.strip()
        
        # Формат "DD.MM.YYYY"
        date_match = re.search(r'(\d{2})\.(\d{2})\.(\d{4})', date_text)
        if date_match:
            try:
                day, month, year = date_match.groups()
                return datetime(int(year), int(month), int(day))
            except:
                pass
        
        return None
    
    def _parse_card(self, card) -> Optional[Dict]:
        """
        Парсинг одной карточки тендера
        
        Args:
            card: BeautifulSoup элемент карточки (app-table-row)
            
        Returns:
            Optional[Dict]: Данные тендера или None если не подходит по дате
        """
        try:
            columns = card.find_all("app-table-column")
            if len(columns) < 5:
                logger.warning("Недостаточно колонок в карточке")
                return None
            
            # Название (column[0]) - убираем "Предмет тендера"
            name_text = columns[0].get_text().strip()
            name = name_text.replace("Предмет тендера", "").strip()
            if not name:
                name = "Не указано"
            
            # Заказчик (column[2])
            company = columns[2].get_text().strip()
            if not company:
                company = "Не указано"
            
            # Дата начала приема заявок (column[3]) - это дата публикации
            date_from_text = columns[3].get_text().strip()
            date_from_obj = self._parse_date(date_from_text)
            
            if not date_from_obj:
                logger.warning(f"Не удалось распарсить дату начала: {date_from_text}")
                return None
            
            # Проверяем, входит ли дата публикации в диапазон days_back (только нижняя граница)
            # Будущие даты тоже учитываются
            today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
            date_from_limit = today - timedelta(days=self.days_back)
            
            # Если дата публикации раньше нижней границы, пропускаем
            if date_from_obj.date() < date_from_limit.date():
                logger.debug(f"Тендер '{name}' пропущен: дата публикации {date_from_obj.date()} раньше {date_from_limit.date()}")
                return None
            
            # Дата окончания приема заявок (column[4])
            date_to_text = columns[4].get_text().strip()
            date_to_obj = self._parse_date(date_to_text)
            
            date_to = None
            date_to_display = "Не указана"
            if date_to_obj:
                date_to = date_to_obj.strftime("%d.%m.%Y")
                date_to_display = date_to_obj.strftime("%d.%m.%Y")
            
            # Ссылка - базовая ссылка на страницу тендеров
            href = self.base_url
            
            # Номер тендера - может быть в названии или отдельно, пока не указан
            uniknumber = ""
            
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
            logger.error(f"Ошибка парсинга карточки: {e}")
            return None
    
    async def parse(self) -> List[Dict]:
        """
        Основной метод парсинга
        
        Returns:
            List[Dict]: Список найденных тендеров
        """
        logger.info("Запуск парсера ПИК")
        
        page = await self.browser_manager.new_page()
        
        try:
            # Переход на страницу
            logger.info(f"Переход на страницу: {self.base_url}")
            await page.goto(self.base_url, wait_until='domcontentloaded', timeout=60000)
            
            # Ждем появления таблицы с карточками
            logger.info("Ожидание появления таблицы...")
            try:
                await page.wait_for_selector('app-table-row', timeout=30000)
                logger.info("✓ Карточки появились в DOM")
            except Exception as e:
                logger.warning(f"⚠ Карточки не появились: {e}")
            
            # Ждем немного для стабилизации
            await page.wait_for_timeout(2000)
            
            # Получаем HTML
            html_content = await page.content()
            soup = BeautifulSoup(html_content, 'html.parser')
            
            # Находим контейнер таблицы
            table_container = soup.find("div", {"class": re.compile("tenders__table")})
            if not table_container:
                logger.warning("Не найдена таблица с тендерами")
                return []
            
            # Находим все карточки (пропускаем первую - заголовок)
            cards = table_container.find_all("app-table-row")
            logger.info(f"Найдено строк в таблице: {len(cards)}")
            
            if len(cards) <= 1:
                logger.info("Нет тендеров для парсинга (только заголовок)")
                return []
            
            # Парсим карточки (пропускаем первую - заголовок)
            tenders = []
            for i, card in enumerate(cards[1:], 1):
                logger.debug(f"Парсинг карточки {i}/{len(cards)-1}")
                tender_data = self._parse_card(card)
                if tender_data:
                    tenders.append(tender_data)
            
            logger.info(f"✓ Парсинг завершен. Найдено тендеров: {len(tenders)}")
            return tenders
            
        except Exception as e:
            logger.error(f"Ошибка при парсинге ПИК: {e}", exc_info=True)
            return []
        finally:
            await page.close()
