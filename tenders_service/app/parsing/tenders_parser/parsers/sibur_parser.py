"""
Парсер для площадки СИБУР
"""
import logging
import re
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from bs4 import BeautifulSoup
from playwright.async_api import Page

logger = logging.getLogger(__name__)


class SiburParser:
    """Парсер для площадки СИБУР"""
    
    def __init__(self, browser_manager, black_list: List[str] = None, white_list: List[str] = None, days_back: int = 7):
        """
        Инициализация парсера СИБУР
        
        Args:
            browser_manager: Менеджер браузера
            black_list: Черный список ключевых слов
            white_list: Белый список ключевых слов
            days_back: Количество дней назад для парсинга
        """
        self.browser_manager = browser_manager
        self.black_list = [word.lower() for word in (black_list or [])]
        self.white_list = [word.lower() for word in (white_list or [])]
        self.days_back = days_back
        self.platform = "Сибур"
        self.base_url = "https://sibur.ru/ru/procurement/buy/"
    
    def _get_urls(self) -> List[str]:
        """
        Генерация URL для парсинга на основе дат
        
        Returns:
            List[str]: Список URL
        """
        today = datetime.now()
        date_from = today - timedelta(days=self.days_back)
        date_to = today
        
        # Форматируем даты в DD.MM.YYYY
        date_from_str = date_from.strftime("%d.%m.%Y")
        date_to_str = date_to.strftime("%d.%m.%Y")
        
        url = (
            f"{self.base_url}?"
            f"catMTR=5"
            f"&PAGEN_1=1"
            f"&start={date_from_str}"
            f"&end={date_to_str}"
        )
        
        return [url]
    
    def _parse_row(self, row) -> Optional[Dict]:
        """
        Парсинг одной строки таблицы
        
        Args:
            row: BeautifulSoup элемент tr
            
        Returns:
            Dict: Данные тендера или None
        """
        try:
            cells = row.find_all('td')
            if not cells or len(cells) < 8:
                return None
            
            tender_data = {}
            tender_data['platform'] = self.platform
            
            # 1. Номер и ссылка (td[0])
            # <td class="table-item"><div class="text1-new table-item__text"><a href="..." ...>Number</a></div>...</td>
            cell_0 = cells[0]
            link_el = cell_0.find('a')
            if link_el:
                tender_data['uniknumber'] = link_el.get_text().strip()
                href = link_el.get('href')
                # Ссылка может быть относительной
                if href and not href.startswith('http'):
                    href = f"https://sibur.ru{href}"
                tender_data['href'] = href
            else:
                # Если ссылки нет, ищем просто текст
                text_div = cell_0.find('div', class_='table-item__text')
                if text_div:
                    tender_data['uniknumber'] = text_div.get_text().strip()
                tender_data['href'] = self.base_url # Fallback
            
            # 2. Название (td[2]) - описание работ
            # <td class="table-item longText"><div class="text1-new table-item__text">Description</div>...</td>
            cell_2 = cells[2]
            text_div = cell_2.find('div', class_='table-item__text')
            if text_div:
                tender_data['name'] = text_div.get_text().strip()
            else:
                tender_data['name'] = "Без названия"
                
            # 3. Организатор (td[6])
            if len(cells) > 6:
                cell_6 = cells[6]
                text_div = cell_6.find('div', class_='table-item__text')
                if text_div:
                    tender_data['company'] = text_div.get_text().strip()
                else:
                    tender_data['company'] = "Сибур"
            
            # 4. Даты
            # Дата публикации td[4]
            if len(cells) > 4:
                cell_4 = cells[4]
                text_div = cell_4.find('div', class_='table-item__text')
                if text_div:
                    pub_date_str = text_div.get_text().strip()
                    tender_data['date_published_display'] = pub_date_str
                    # Парсинг даты DD.MM.YYYY
                    try:
                        dt = datetime.strptime(pub_date_str, "%d.%m.%Y")
                        tender_data['date_published'] = dt.strftime("%d.%m.%Y")
                    except:
                        pass
            
            # Дата окончания td[5]
            if len(cells) > 5:
                cell_5 = cells[5]
                text_div = cell_5.find('div', class_='table-item__text')
                if text_div:
                    end_date_str = text_div.get_text().strip()
                    tender_data['date_to_display'] = end_date_str
                    # Парсинг даты с временем DD.MM.YYYY HH:MM:SS
                    try:
                        # Пробуем с временем
                        dt = datetime.strptime(end_date_str, "%d.%m.%Y %H:%M:%S")
                        tender_data['date_to'] = dt.strftime("%d.%m.%Y")
                    except ValueError:
                        try:
                            # Пробуем без времени
                            dt = datetime.strptime(end_date_str, "%d.%m.%Y")
                            tender_data['date_to'] = dt.strftime("%d.%m.%Y")
                        except:
                            pass
            
            # 5. Цена
            # В таблице нет явной колонки с ценой. Ставим None, чтобы пройти фильтр по цене (None пропускается)
            tender_data['sum'] = None
            tender_data['price_display'] = "Не указана"
            
            return tender_data
            
        except Exception as e:
            logger.error(f"Ошибка при парсинге строки таблицы: {e}")
            return None

    async def parse(self) -> List[Dict]:
        """
        Основной метод парсинга
        
        Returns:
            List[Dict]: Список найденных тендеров
        """
        logger.info("Запуск парсера СИБУР")
        
        urls = self._get_urls()
        first_url = urls[0]
        
        page = await self.browser_manager.new_page()
        
        try:
            logger.info(f"Переход на страницу: {first_url}")
            
            # Переходим на страницу и ждем загрузки DOM
            await page.goto(first_url, wait_until='domcontentloaded', timeout=60000)
            
            # Специальное ожидание для исчезновения прелоадера (логотип с анимацией)
            # Обычно занимает 3-5 секунд
            logger.info("Ожидание исчезновения прелоадера (5 сек)...")
            await page.wait_for_timeout(5000)
            
            # Дополнительно можно подождать появления основного контента
            try:
                # Ждем появления таблицы
                await page.wait_for_selector('.table__table-body', timeout=10000)
                logger.info("Таблица с результатами найдена")
            except:
                logger.warning("Таблица с результатами не найдена (возможно нет тендеров)")
            
            logger.info("Страница успешно открыта и готова к парсингу")
            
            # Получаем HTML
            html_content = await page.content()
            soup = BeautifulSoup(html_content, 'html.parser')
            
            all_tenders = []
            
            # Ищем тело таблицы
            table_body = soup.find(class_='table__table-body')
            if table_body:
                # Ищем все строки
                rows = table_body.find_all('tr')
                logger.info(f"Найдено строк в таблице: {len(rows)}")
                
                for i, row in enumerate(rows):
                    tender_data = self._parse_row(row)
                    if tender_data:
                        # Проверяем фильтры (черный/белый список)
                        # Здесь базовая проверка, более детальная в parser_runner
                        all_tenders.append(tender_data)
                        logger.info(f"  Найден тендер: {tender_data.get('name', '')[:50]}... ({tender_data.get('date_published', '')})")
            else:
                logger.warning("Не найден контейнер table__table-body")
            
            logger.info(f"Всего найдено тендеров: {len(all_tenders)}")
            return all_tenders
            
        except Exception as e:
            logger.error(f"Ошибка при парсинге СИБУР: {e}")
            return []
        finally:
            # Страница закроется менеджером или здесь, если нужно
            # В текущей архитектуре BrowserManager.new_page() возвращает page, 
            # который потом нужно закрыть. В TekTorgParser этого нет в finally, 
            # но page закрывается контекстным менеджером в BrowserManager? 
            # Нет, BrowserManager.new_page() просто возвращает page.
            # Лучше закрыть страницу.
            await page.close()
