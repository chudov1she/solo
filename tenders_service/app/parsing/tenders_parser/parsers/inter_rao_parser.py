"""
Парсер для площадки Интер РАО
"""
import re
import logging
from typing import List, Dict, Optional
from datetime import datetime
from bs4 import BeautifulSoup
from playwright.async_api import Page

logger = logging.getLogger(__name__)


class InterRaoParser:
    """Парсер для площадки Интер РАО"""
    
    def __init__(self, browser_manager, black_list: List[str] = None, white_list: List[str] = None, days_back: int = 1):
        """
        Инициализация парсера Интер РАО
        
        Args:
            browser_manager: Менеджер браузера
            black_list: Черный список ключевых слов (не используется для Интер РАО)
            white_list: Белый список ключевых слов
            days_back: Количество дней назад для парсинга (дата публикации на площадке недоступна)
        """
        self.browser_manager = browser_manager
        self.black_list = [word.lower() for word in (black_list or [])]
        self.white_list = [word.lower() for word in (white_list or [])]
        self.days_back = days_back
        self.platform = "Интер РАО"
        self.base_url = "https://interrao-zakupki.ru/suppliers/accreditation/notice/112664/akkred@interrao.ru?SIZEN_1=10"
    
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
            card: BeautifulSoup элемент карточки (li)
            
        Returns:
            Optional[Dict]: Данные тендера или None
        """
        try:
            # Находим ссылку
            link_elem = card.find("a")
            if not link_elem:
                return None
            
            link_text = link_elem.get_text()
            
            # Название - извлекаем только нецифровые символы и очищаем
            name = "".join(re.findall(r"\D+", link_text))
            name = name.replace(".. – ..", "").replace("\n", "").replace("\t", "").strip()
            
            if not name:
                name = "Не указано"
            
            # Ссылка
            href_path = link_elem.get("href", "")
            if href_path:
                if href_path.startswith("http"):
                    href = href_path
                else:
                    href = "https://interrao-zakupki.ru" + href_path
            else:
                href = self.base_url
            
            # Дата окончания - извлекаем последнюю дату из текста ссылки
            dates = re.findall(r'\d+\.\d+\.\d+', link_text)
            date_to = None
            date_to_display = "Не указана"
            
            if dates:
                date_to_text = dates[-1]  # Берем последнюю дату
                date_to_obj = self._parse_date(date_to_text)
                if date_to_obj:
                    date_to = date_to_obj.strftime("%d.%m.%Y")
                    date_to_display = date_to
            
            # Компания всегда "ИНТЕР РАО"
            company = "ИНТЕР РАО"
            
            tender_data = {
                'item_type': 'news',
                'platform': self.platform,
                'company': company,
                'name': name,
                'uniknumber': None,  # Нет уникального номера
                'href': href,
                'sum': None,  # Цены нет
                'price_display': "Не указана",
                'date_to': date_to,
                'date_to_display': date_to_display
            }
            
            return tender_data
        except Exception as e:
            logger.error(f"Ошибка парсинга карточки Интер РАО: {e}")
            return None

    def _is_actual_by_deadline(self, tender_data: Dict) -> bool:
        """
        Для Интер РАО ориентируемся на дату окончания:
        оставляем только актуальные позиции (с дедлайном сегодня или позже).
        """
        date_to_text = (tender_data.get("date_to") or "").strip()
        if not date_to_text:
            return True
        date_to_obj = self._parse_date(date_to_text)
        if not date_to_obj:
            return True
        today = datetime.now().date()
        return date_to_obj.date() >= today
    
    async def parse(self) -> List[Dict]:
        """
        Основной метод парсинга
        
        Returns:
            List[Dict]: Список распарсенных тендеров
        """
        logger.info("Запуск парсера Интер РАО")
        
        page = await self.browser_manager.new_page()
        all_tenders = []
        
        try:
            logger.info(f"Переход на страницу: {self.base_url}")
            await page.goto(self.base_url, wait_until='domcontentloaded', timeout=60000)
            
            # Ждем появления списка
            await page.wait_for_selector("ul.docs-list.terms.arrows", timeout=30000)
            await page.wait_for_timeout(1000)  # Небольшая пауза для стабилизации
            
            # Получаем HTML
            html = await page.content()
            soup = BeautifulSoup(html, 'html.parser')
            
            # Находим список карточек
            cards_list = soup.find("ul", {"class": "docs-list terms arrows"})
            if not cards_list:
                logger.warning("Не найдено списка карточек на странице")
                return []
            
            cards = cards_list.find_all("li")
            logger.info(f"Найдено карточек на странице: {len(cards)}")
            
            # Парсим каждую карточку
            for i, card in enumerate(cards, 1):
                tender_data = self._parse_card(card)
                if tender_data:
                    if not self._is_actual_by_deadline(tender_data):
                        logger.debug(
                            "  [%s] Пропущен неактуальный тендер (date_to=%s): %s",
                            i,
                            tender_data.get("date_to"),
                            (tender_data.get("name") or "")[:80],
                        )
                        continue
                    all_tenders.append(tender_data)
                    logger.debug(f"  [{i}] Добавлен тендер: {tender_data.get('name')[:50]}...")
            
            logger.info(f"\n✓ Всего успешно распарсено тендеров: {len(all_tenders)}")
            return all_tenders
        except Exception as e:
            logger.error(f"Ошибка при парсинге Интер РАО: {e}")
            return []
        finally:
            await page.close()
