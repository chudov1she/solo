"""
Парсер для площадки НОВАТЭК
"""
import re
import logging
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from bs4 import BeautifulSoup
from playwright.async_api import Page

from ..utils.date_utils import MONTHS

logger = logging.getLogger(__name__)


class NovatekParser:
    """Парсер для площадки НОВАТЭК"""
    
    def __init__(self, browser_manager, black_list: List[str] = None, white_list: List[str] = None, days_back: int = 1):
        """
        Инициализация парсера НОВАТЭК
        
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
        self.platform = "НОВАТЭК"
        self.base_url = "https://www.novatek.ru/ru/about/tenders/service/"
    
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
        Парсинг даты из формата "21 января 2026"
        
        Args:
            date_text: Текст даты
            
        Returns:
            Optional[datetime]: Объект datetime или None
        """
        try:
            # Убираем лишние пробелы и разбиваем
            date_text = date_text.strip()
            parts = date_text.split()
            
            if len(parts) >= 3:
                day = int(parts[0])
                month_name = parts[1].lower()
                year = int(parts[2])
                
                if month_name in MONTHS:
                    month = int(MONTHS[month_name])
                    return datetime(year, month, day)
        except Exception as e:
            logger.debug(f"Ошибка парсинга даты '{date_text}': {e}")
        
        return None
    
    def _parse_card(self, card) -> Optional[Dict]:
        """
        Парсинг одной карточки тендера
        
        Args:
            card: BeautifulSoup элемент карточки
            
        Returns:
            Optional[Dict]: Данные тендера или None если не подходит по дате
        """
        try:
            tds = card.find_all("div", {"class": "td"})
            if len(tds) < 4:
                return None
            
            # Название и ссылка
            name_elem = tds[0]
            link_elem = name_elem.find("a")
            if not link_elem:
                return None
            
            name = link_elem.get_text().strip().replace("Тендер", "").strip()
            href_path = link_elem.get("href", "")
            if href_path.startswith("http"):
                href = href_path
            else:
                href = "https://www.novatek.ru" + href_path
            
            # Заказчик
            # Убираем текст из скрытых заголовков
            company = tds[1].get_text().strip()
            # Убираем "Заказчик" если есть
            company = re.sub(r'Заказчик\s*', '', company, flags=re.IGNORECASE).strip()
            if not company:
                company = "Не указано"
            
            # Дата начала сбора оферт (публикация)
            # Убираем текст из скрытых заголовков
            date_from_text = tds[2].get_text().strip()
            # Убираем "Начало сбора оферт" если есть
            date_from_text = re.sub(r'Начало\s+сбора\s+оферт\s*', '', date_from_text, flags=re.IGNORECASE).strip()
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
            
            # Дата окончания сбора оферт
            # Убираем текст из скрытых заголовков
            date_to_text = tds[3].get_text().strip()
            # Убираем "Окончание сбора оферт" если есть
            date_to_text = re.sub(r'Окончание\s+сбора\s+оферт\s*', '', date_to_text, flags=re.IGNORECASE).strip()
            date_to_obj = self._parse_date(date_to_text)
            
            date_to = None
            date_to_display = "Не указана"
            if date_to_obj:
                date_to = date_to_obj.strftime("%d.%m.%Y")
                date_to_display = date_to_obj.strftime("%d.%m.%Y")
            
            tender_data = {
                'platform': self.platform,
                'company': company,
                'name': name,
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
        logger.info("Запуск парсера НОВАТЭК")
        
        page = await self.browser_manager.new_page()
        
        try:
            # Переход на страницу
            logger.info(f"Переход на страницу: {self.base_url}")
            await page.goto(self.base_url, wait_until='domcontentloaded', timeout=60000)
            
            # Ждем появления таблицы
            logger.info("Ожидание появления таблицы...")
            try:
                await page.wait_for_selector('div.tlike', timeout=30000)
                logger.info("✓ Таблица появилась в DOM")
            except Exception as e:
                logger.warning(f"⚠ Не дождались появления таблицы: {e}")
            
            # Ждем немного для стабилизации
            await page.wait_for_timeout(2000)
            
            # Получаем HTML
            html_content = await page.content()
            soup = BeautifulSoup(html_content, 'html.parser')
            
            # Находим все карточки (пропускаем первую - заголовок)
            tlike_elem = soup.find("div", {"class": "tlike"})
            if not tlike_elem:
                logger.warning("Не найдена таблица с тендерами")
                return []
            
            cards = tlike_elem.find_all("div", {"class": "tr"})
            logger.info(f"Найдено строк в таблице: {len(cards)}")
            
            if len(cards) <= 1:
                logger.info("Нет тендеров для парсинга")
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
            logger.error(f"Ошибка при парсинге НОВАТЭК: {e}")
            return []
        finally:
            await page.close()
