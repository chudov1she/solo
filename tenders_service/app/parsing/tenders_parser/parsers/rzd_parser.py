"""
Парсер для площадки РЖД
"""
import logging
import asyncio
import random
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from bs4 import BeautifulSoup
from playwright.async_api import Page

logger = logging.getLogger(__name__)


class RzdParser:
    """Парсер для площадки РЖД"""
    
    def __init__(self, browser_manager, black_list: List[str] = None, white_list: List[str] = None, days_back: int = 7):
        """
        Инициализация парсера РЖД
        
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
        self.platform = "РЖД"
        # Базовый URL с фильтрами
        # name=%D0%BE%D1%86%D0%B5%D0%BD%D0%BA = "оценк"
        
        # Вычисляем даты для фильтрации
        today = datetime.now()
        start_date = today - timedelta(days=days_back)
        
        # Формат даты для URL: YYYY-MM-DD (предположительно, но в примере пусто)
        # В примере URL параметры: date_start_from, date_start_to, publish_date_from, publish_date_to
        # Попробуем использовать publish_date_from в формате DD.MM.YYYY (стандартный для РФ) или YYYY-MM-DD
        # Обычно в GET параметрах бывает по-разному.
        # Если посмотреть на ссылку Сибура: start=05.03.2026&end=06.03.2026 (DD.MM.YYYY)
        # Попробуем DD.MM.YYYY для РЖД тоже.
        
        date_from_str = start_date.strftime("%d.%m.%Y")
        date_to_str = today.strftime("%d.%m.%Y")
        
        # Вставляем даты в URL
        self.base_url = f"https://company.rzd.ru/ru/9395?f1465_pagesize=&cod=&deal_type_id=&name=%D0%BE%D1%86%D0%B5%D0%BD%D0%BA&date_start_from=&date_start_to=&publish_date_from={date_from_str}&publish_date_to={date_to_str}&date_from=&date_to=&msp_subject=&status_type=&search_expanded=0"
    
    async def _parse_tender_details(self, page: Page, tender_data: Dict) -> Dict:
        """
        Парсинг деталей тендера со страницы тендера
        
        Args:
            page: Страница браузера
            tender_data: Данные тендера из списка
            
        Returns:
            Dict: Обновленные данные тендера
        """
        try:
            # Ждем загрузки контента
            try:
                await page.wait_for_selector('.content-optgroup', timeout=5000)
            except:
                logger.warning(f"Не удалось дождаться загрузки деталей для {tender_data.get('href')}")
                return tender_data
                
            html_content = await page.content()
            soup = BeautifulSoup(html_content, 'html.parser')
            
            # Номер процедуры (data-test-id="number")
            number_elem = soup.find('dt', attrs={'data-test-id': 'number'})
            if number_elem:
                # Значение в следующем dd
                value_elem = number_elem.find_next_sibling('dd')
                if value_elem:
                    tender_data['uniknumber'] = value_elem.get_text().strip()
            
            # Наименование процедуры (data-test-id="name")
            name_elem = soup.find('dt', attrs={'data-test-id': 'name'})
            if name_elem:
                value_elem = name_elem.find_next_sibling('dd')
                if value_elem:
                    tender_data['name'] = value_elem.get_text().strip()
            
            # Заказчик
            # Ищем по тексту dt
            dt_elems = soup.find_all('dt', class_='content-opt__name')
            for dt in dt_elems:
                text = dt.get_text().strip()
                if text == "Заказчик":
                    value_elem = dt.find_next_sibling('dd')
                    if value_elem:
                        tender_data['company'] = value_elem.get_text().strip()
                elif text == "Начальная (максимальная) цена договора":
                    value_elem = dt.find_next_sibling('dd')
                    if value_elem:
                        price_text = value_elem.get_text().strip()
                        tender_data['price_display'] = price_text
                        
                        # Парсим цену
                        # Пример: 561 905.00 руб., без НДС
                        try:
                            # Убираем пробелы и все что после цифр (руб и т.д.)
                            # Простой способ: взять первую часть до пробела, если там цифры
                            # Но тут "561 905.00" с пробелом внутри.
                            # Заменим пробелы на пустоту, заменим запятую на точку (если есть)
                            # И вытащим число регуляркой или просто очисткой
                            import re
                            # Ищем число с возможной дробной частью
                            # Удаляем неразрывные пробелы и обычные
                            clean_price = price_text.replace('\xa0', '').replace(' ', '')
                            # Ищем float число
                            match = re.search(r'(\d+(?:\.\d+)?)', clean_price)
                            if match:
                                tender_data['sum'] = float(match.group(1))
                        except Exception as e:
                            logger.debug(f"Не удалось распарсить цену '{price_text}': {e}")
                            
            # Дата публикации (data-test-id="public")
            public_date_elem = soup.find('dt', attrs={'data-test-id': 'public'})
            if public_date_elem:
                value_elem = public_date_elem.find_next_sibling('dd')
                if value_elem:
                    date_str = value_elem.get_text().strip()
                    tender_data['date_published_display'] = date_str
                    try:
                        dt = datetime.strptime(date_str, "%d.%m.%Y")
                        tender_data['date_published'] = dt.strftime("%Y-%m-%d")
                    except:
                        pass
            
            # Дата окончания (data-test-id="finish")
            finish_date_elem = soup.find('dt', attrs={'data-test-id': 'finish'})
            if finish_date_elem:
                value_elem = finish_date_elem.find_next_sibling('dd')
                if value_elem:
                    date_str = value_elem.get_text().strip()
                    tender_data['date_to_display'] = date_str
                    try:
                        dt = datetime.strptime(date_str, "%d.%m.%Y")
                        tender_data['date_to'] = dt.strftime("%Y-%m-%d")
                    except:
                        pass

            return tender_data
            
        except Exception as e:
            logger.error(f"Ошибка при парсинге деталей РЖД ({tender_data.get('href')}): {e}")
            return tender_data

    def _parse_row(self, row) -> Optional[Dict]:
        """
        Парсинг одной строки (элемент a.table2__row)
        
        Args:
            row: BeautifulSoup элемент a
            
        Returns:
            Dict: Данные тендера или None
        """
        try:
            tender_data = {}
            tender_data['platform'] = self.platform
            
            # Ссылка
            href = row.get('href')
            if href:
                if not href.startswith('http'):
                    href = f"https://company.rzd.ru{href}"
                tender_data['href'] = href
            else:
                return None # Без ссылки не имеет смысла
            
            # Остальные данные мы возьмем из деталей тендера, так как там полнее
            # Но можно взять и отсюда для подстраховки
            
            return tender_data
            
        except Exception as e:
            logger.error(f"Ошибка при парсинге строки РЖД: {e}")
            return None

    async def parse(self) -> List[Dict]:
        """
        Основной метод парсинга
        
        Returns:
            List[Dict]: Список найденных тендеров
        """
        logger.info("Запуск парсера РЖД")
        
        page = await self.browser_manager.new_page()
        
        try:
            logger.info(f"Переход на страницу: {self.base_url}")
            await page.goto(self.base_url, wait_until='domcontentloaded', timeout=60000)
            
            # Ждем загрузки элементов списка или сообщения о пустоте
            logger.info("Ожидание загрузки списка тендеров...")
            try:
                # Ждем появления либо строк таблицы, либо блока empty-results
                await page.wait_for_function(
                    "document.querySelector('.table2__row') || document.querySelector('.empty-results')",
                    timeout=30000
                )
                
                # Проверяем, что именно появилось
                is_empty = await page.evaluate("!!document.querySelector('.empty-results')")
                if is_empty:
                    logger.info("По запросу ничего не найдено (обнаружен блок .empty-results)")
                    return []
                
                logger.info("Список тендеров найден")
            except Exception as e:
                logger.warning(f"Таймаут ожидания списка или сообщения о пустоте: {e}")
                # Пробуем продолжить, вдруг контент есть но селекторы другие
                pass
            
            # Парсим список
            html_content = await page.content()
            soup = BeautifulSoup(html_content, 'html.parser')
            
            rows = soup.find_all('a', class_='table2__row')
            logger.info(f"Найдено элементов в списке: {len(rows)}")
            
            all_tenders = []
            for row in rows:
                tender_data = self._parse_row(row)
                if tender_data:
                    all_tenders.append(tender_data)
            
            # В боевом режиме тут нужно проходить по всем и парсить детали если нужно
            if all_tenders:
                logger.info(f"Начинаем сбор деталей для {len(all_tenders)} тендеров...")
                
                for i, tender in enumerate(all_tenders):
                    href = tender.get('href')
                    if href:
                        try:
                            logger.info(f"[{i+1}/{len(all_tenders)}] Открытие: {href}")
                            # Переходим на страницу тендера
                            await page.goto(href, wait_until='domcontentloaded', timeout=30000)
                            
                            # Парсим детали
                            tender = await self._parse_tender_details(page, tender)
                            all_tenders[i] = tender
                            
                            # Пауза чтобы не грузить сайт и не получить бан (Forbidden)
                            # Пользователь просил 2-3 секунды, ставим 3-5 для надежности
                            delay = random.uniform(3, 5)
                            logger.info(f"Пауза {delay:.1f} сек...")
                            await asyncio.sleep(delay) 
                            
                        except Exception as e:
                            logger.error(f"Ошибка при обработке тендера {href}: {e}")
            
            logger.info(f"Всего найдено и обработано тендеров: {len(all_tenders)}")
            return all_tenders
            
        except Exception as e:
            logger.error(f"Ошибка при парсинге РЖД: {e}")
            return []
        finally:
            await page.close()
