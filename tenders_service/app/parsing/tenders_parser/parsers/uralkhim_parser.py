"""
Парсер для площадки Уралхим
"""
import re
import logging
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from bs4 import BeautifulSoup
from playwright.async_api import Page

logger = logging.getLogger(__name__)


class UralkhimParser:
    """Парсер для площадки Уралхим"""
    
    def __init__(self, browser_manager, black_list: List[str] = None, white_list: List[str] = None, days_back: int = 1):
        """
        Инициализация парсера Уралхим
        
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
        self.platform = "Уралхим"
        self.base_url = "https://www.uralchem.ru/purchase/tenders/"
    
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
            card: BeautifulSoup элемент карточки
            
        Returns:
            Optional[Dict]: Данные тендера или None если не подходит
        """
        try:
            # Компания
            company_elem = card.find("div", {"class": "item-affiliate"})
            if not company_elem:
                return None
            
            company_link = company_elem.find("a")
            company = company_link.get_text().strip() if company_link else company_elem.get_text().strip()
            if not company:
                company = "Не указано"
            
            # Название и ссылка
            name_elem = card.find("div", {"class": "item-text"})
            if not name_elem:
                return None
            
            name = name_elem.get_text().strip()
            if not name:
                name = "Не указано"
            
            href = ""
            link_elem = name_elem.find("a")
            if link_elem:
                href_path = link_elem.get("href", "").strip()
                if href_path:
                    if href_path.startswith("http"):
                        href = href_path
                    else:
                        # Всегда добавляем / между доменом и путём (path может быть /upload/... или upload/...)
                        href = "https://www.uralchem.ru/" + href_path.lstrip("/")
            
            # Дата окончания приема заявок
            date_elem = card.find("div", {"class": "item-date"})
            date_to_obj = None
            date_to = None
            date_to_display = "Не указана"
            
            if date_elem:
                date_text = date_elem.get_text().strip()
                # Извлекаем дату после "приема заявок:"
                if "приема заявок:" in date_text:
                    date_part = date_text.split("приема заявок:")[-1].strip()
                    # Берем первую часть (дату)
                    date_part = date_part.split()[0] if date_part.split() else ""
                    if date_part:
                        date_to_obj = self._parse_date(date_part)
                        if date_to_obj:
                            date_to = date_to_obj.strftime("%d.%m.%Y")
                            date_to_display = date_to
            
            # На этой площадке нет даты публикации в карточке, поэтому не фильтруем по days_back
            # Берем все тендеры
            
            tender_data = {
                'platform': self.platform,
                'company': company,
                'name': name,
                'uniknumber': None,  # На этой площадке нет уникального номера в списке
                'href': href,
                'sum': None,  # Цены нет на этой площадке
                'price_display': "Не указана",
                'date_to': date_to,
                'date_to_display': date_to_display
            }
            
            return tender_data
        except Exception as e:
            logger.error(f"Ошибка парсинга карточки Уралхим: {e}")
            return None
    
    async def parse(self) -> List[Dict]:
        """
        Основной метод парсинга
        
        Returns:
            List[Dict]: Список распарсенных тендеров
        """
        logger.info("Запуск парсера Уралхим")
        
        page = await self.browser_manager.new_page()
        all_tenders = []
        
        try:
            # Переход на страницу
            logger.info(f"Переход на страницу: {self.base_url}")
            await page.goto(self.base_url, wait_until='domcontentloaded', timeout=60000)
            
            # Ждем загрузки карточек
            try:
                await page.wait_for_selector('div.tenders-item', timeout=30000)
                logger.info("✓ Страница загружена")
            except Exception as e:
                logger.warning(f"⚠ Не удалось загрузить карточки: {e}")
                return []
            
            # Получаем HTML
            html_content = await page.content()
            soup = BeautifulSoup(html_content, 'html.parser')
            
            # Находим все карточки
            cards = soup.find_all("div", {"class": "tenders-item"})
            logger.info(f"Найдено карточек: {len(cards)}")
            
            for i, card in enumerate(cards, 1):
                tender_data = self._parse_card(card)
                if tender_data:
                    all_tenders.append(tender_data)
                    logger.debug(f"  Добавлен тендер: {tender_data.get('name')[:50]}...")
            
            logger.info(f"\n✓ Всего успешно распарсено тендеров: {len(all_tenders)}")
            return all_tenders
        finally:
            await page.close()
