"""
Парсер для площадки АСВ (Агентство по страхованию вкладов)
Парсит данные об аккредитации оценочных компаний
"""
import re
import logging
import json
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from bs4 import BeautifulSoup
from playwright.async_api import Page

logger = logging.getLogger(__name__)


class AsvParser:
    """Парсер для площадки АСВ (аккредитация оценочных компаний)"""
    
    def __init__(self, browser_manager, black_list: List[str] = None, white_list: List[str] = None, days_back: int = 1):
        """
        Инициализация парсера АСВ
        
        Args:
            browser_manager: Менеджер браузера
            black_list: Черный список ключевых слов
            white_list: Белый список ключевых слов
            days_back: Количество дней назад для парсинга (не используется, т.к. это не тендеры)
        """
        self.browser_manager = browser_manager
        self.black_list = [word.lower() for word in (black_list or [])]
        self.white_list = [word.lower() for word in (white_list or [])]
        self.days_back = days_back
        self.platform = "АСВ"
        self.api_url = "https://www.asv.org.ru/api/v1/?action=messages.getList"
        self.base_href = "https://www.asv.org.ru/accredited-organizations?section=declaration&news-tags=&news-date=all"
    
    def _check_keywords(self, tender_data: Dict) -> bool:
        """
        Проверка на соответствие ключевым словам
        
        Args:
            tender_data: Данные
        
        Returns:
            bool: True если проходит фильтрацию
        """
        from ..filters.keyword_filter import KeywordFilter
        
        # Используем KeywordFilter для проверки
        filter_instance = KeywordFilter(self.black_list, self.white_list)
        return filter_instance.check(tender_data)
    
    async def _fetch_api_data(self, page: Page) -> Optional[Dict]:
        """
        Получение данных из API АСВ
        
        Args:
            page: Страница Playwright для выполнения запроса
            
        Returns:
            Optional[Dict]: JSON данные или None
        """
        try:
            payload = {
                "action": "messages.getList",
                "query": {
                    "filter": {
                        "withoutDate": True,
                        "section": ["accredited-organizations"]
                    },
                    "navigation": {
                        "limit": "15",
                        "offset": 15
                    }
                }
            }
            
            # Выполняем POST запрос через Playwright
            response = await page.request.post(
                self.api_url,
                headers={
                    'Content-Type': 'text/plain',
                },
                data=json.dumps(payload)
            )
            
            if response.status != 200:
                logger.warning(f"API вернул статус {response.status}")
                return None
            
            data = await response.json()
            return data
        except Exception as e:
            logger.error(f"Ошибка при запросе к API АСВ: {e}")
            return None
    
    def _parse_date_from_api(self, date_value) -> Optional[datetime]:
        """
        Парсинг даты из API ответа
        
        Args:
            date_value: Значение даты из API (может быть строкой, числом или datetime)
            
        Returns:
            Optional[datetime]: Объект datetime или None
        """
        try:
            if not date_value:
                return None
            
            # Если это уже datetime объект
            if isinstance(date_value, datetime):
                return date_value
            
            # Если это число (timestamp в секундах или миллисекундах)
            if isinstance(date_value, (int, float)):
                # Пробуем как секунды
                try:
                    return datetime.fromtimestamp(date_value)
                except (ValueError, OSError):
                    # Пробуем как миллисекунды
                    try:
                        return datetime.fromtimestamp(date_value / 1000)
                    except (ValueError, OSError):
                        pass
                return None
            
            # Преобразуем в строку
            date_str = str(date_value).strip()
            if not date_str:
                return None
            
            # Формат YYYY-MM-DD
            match = re.search(r'(\d{4})-(\d{2})-(\d{2})', date_str)
            if match:
                year, month, day = match.groups()
                return datetime(int(year), int(month), int(day))
            
            # Формат DD.MM.YYYY
            match = re.search(r'(\d{1,2})\.(\d{1,2})\.(\d{4})', date_str)
            if match:
                day, month, year = match.groups()
                return datetime(int(year), int(month), int(day))
            
            # Пробуем распарсить как ISO формат
            try:
                return datetime.fromisoformat(date_str.replace('Z', '+00:00'))
            except:
                pass
            
        except Exception as e:
            logger.debug(f"Ошибка парсинга даты из API '{date_value}': {e}")
        
        return None
    
    def _parse_item(self, item: Dict) -> Optional[Dict]:
        """
        Парсинг одного элемента из API ответа
        
        Args:
            item: Элемент из newsItems
            
        Returns:
            Optional[Dict]: Данные или None
        """
        try:
            # Название
            name = item.get("title", "").replace("&nbsp;", " ").strip()
            if not name:
                return None
            
            # Дата публикации из поля "date" в формате "22.01.2026"
            date_from_obj = None
            if "date" in item and item["date"]:
                date_from_obj = self._parse_date_from_api(item["date"])
            
            # Если дата не найдена, пропускаем элемент
            if not date_from_obj:
                logger.warning(f"Не удалось найти дату публикации для элемента: {name[:50]}")
                return None
            
            # Проверяем, входит ли дата публикации в диапазон days_back (только нижняя граница)
            # Будущие даты тоже учитываются
            today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
            date_from_limit = today - timedelta(days=self.days_back)
            
            # Если дата публикации раньше нижней границы, пропускаем
            if date_from_obj.date() < date_from_limit.date():
                logger.debug(f"Элемент '{name}' пропущен: дата публикации {date_from_obj.date()} раньше {date_from_limit.date()}")
                return None
            
            # Компания всегда "АСВ"
            company = "АСВ"
            
            # Дата окончания = дата публикации + 14 дней
            date_to_obj = date_from_obj + timedelta(days=14)
            date_to = date_to_obj.strftime("%d.%m.%Y")
            date_to_display = date_to
            
            tender_data = {
                'item_type': 'news',
                'platform': self.platform,
                'company': company,
                'name': name,
                'uniknumber': None,  # Нет уникального номера
                'href': self.base_href,  # Всегда одна ссылка
                'sum': None,  # Цены нет
                'price_display': "Не указана",
                'date_to': date_to,
                'date_to_display': date_to_display
            }
            
            return tender_data
        except Exception as e:
            logger.error(f"Ошибка парсинга элемента АСВ: {e}")
            return None
    
    async def parse(self) -> List[Dict]:
        """
        Основной метод парсинга
        
        Returns:
            List[Dict]: Список распарсенных данных об аккредитации
        """
        logger.info("Запуск парсера АСВ")
        
        page = await self.browser_manager.new_page()
        all_items = []
        
        try:
            # Переходим на базовую страницу для инициализации сессии
            logger.info(f"Переход на базовую страницу: {self.base_href}")
            await page.goto(self.base_href, wait_until='domcontentloaded', timeout=60000)
            await page.wait_for_timeout(2000)  # Небольшая пауза
            
            # Получаем данные из API
            logger.info("Запрос данных из API АСВ")
            api_data = await self._fetch_api_data(page)
            
            if not api_data:
                logger.warning("Не удалось получить данные из API")
                return []
            
            # Парсим данные
            result = api_data.get("result", {})
            news_items = result.get("newsItems", [])
            logger.info(f"Получено элементов из API: {len(news_items)}")
            
            for i, item in enumerate(news_items, 1):
                item_data = self._parse_item(item)
                if item_data:
                    all_items.append(item_data)
                    logger.debug(f"  [{i}] Добавлен элемент: {item_data.get('name')[:50]}...")
            
            logger.info(f"\n✓ Всего успешно распарсено элементов: {len(all_items)}")
            return all_items
        finally:
            await page.close()
