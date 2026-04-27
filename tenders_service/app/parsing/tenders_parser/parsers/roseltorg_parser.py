"""
Парсер для площадки Росэлторг
"""
import re
import asyncio
import math
import logging
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from bs4 import BeautifulSoup
from playwright.async_api import Page

logger = logging.getLogger(__name__)


class RoseltorgParser:
    """Парсер для площадки Росэлторг"""
    
    def __init__(self, browser_manager, black_list: List[str] = None, white_list: List[str] = None, days_back: int = 1, min_price: int = 50000):
        """
        Инициализация парсера Росэлторг
        
        Args:
            browser_manager: Менеджер браузера
            black_list: Черный список ключевых слов
            white_list: Белый список ключевых слов
            days_back: Количество дней назад для парсинга (по умолчанию 1 - вчера и сегодня)
            min_price: Минимальная цена
        """
        self.browser_manager = browser_manager
        self.black_list = [word.lower() for word in (black_list or [])]
        self.white_list = [word.lower() for word in (white_list or [])]
        self.days_back = days_back
        self.min_price = min_price
        self.platform = "Росэлторг"
        self.base_url = "https://www.roseltorg.ru/procedures/search"
    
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
    
    def _get_urls(self) -> List[str]:
        """
        Генерация URL для парсинга на основе дат
        
        Returns:
            List[str]: Список URL для парсинга
        """
        # Вычисляем даты
        # days_back - количество дней назад:
        #   0 = только сегодня
        #   1 = вчера и сегодня
        #   7 = последние 7 дней включая сегодня
        today = datetime.now()
        date_from = today - timedelta(days=self.days_back)
        date_to = today
        
        # Форматируем даты в формат DD.MM.YY
        date_from_str = date_from.strftime("%d.%m.%y")
        date_to_str = date_to.strftime("%d.%m.%y")
        
        # Формируем URL для первой страницы
        url = (
            f"{self.base_url}?"
            f"sale=1&"
            f"status%5B%5D=0&"
            f"start_price={self.min_price}&"
            f"currency=RUB&"
            f"start_date_published={date_from_str}&"
            f"end_date_published={date_to_str}&"
            f"page=1"
        )
        
        return [url]
    
    async def _close_modal_attempt(self, page: Page):
        """Внутренняя функция для попытки закрытия модального окна"""
        # Пробуем найти модальное окно onboarding
        modal_selector = 'div.MuiBox-root.css-j7qwjs'
        modal_exists = await page.locator(modal_selector).count()
        
        if modal_exists > 0:
            logger.info("Обнаружено модальное окно onboarding, закрываем...")
            
            # Проверяем, есть ли кнопка "Дальше" (первое окно)
            next_button = page.locator('button:has-text("Дальше")')
            if await next_button.count() > 0:
                # Есть кнопка "Дальше" - нажимаем её
                await next_button.click()
                logger.info("✓ Нажата кнопка 'Дальше'")
                await page.wait_for_timeout(500)
                
                # Ищем кнопку "Хорошо" во втором окне
                ok_button = page.locator('button:has-text("Хорошо"), button[aria-label="Хорошо"]')
                if await ok_button.count() > 0:
                    await ok_button.click()
                    logger.info("✓ Нажата кнопка 'Хорошо'")
                else:
                    # Если кнопки "Хорошо" нет, закрываем кликом
                    await page.mouse.click(50, 50)
                    logger.info("✓ Второе окно закрыто кликом")
            else:
                # Нет кнопки "Дальше" - просто закрываем кликом
                await page.mouse.click(50, 50)
                logger.info("✓ Модальное окно закрыто кликом")
    
    async def _close_onboarding_modal(self, page: Page):
        """
        Закрытие модального окна onboarding, если оно появилось
        Максимальное время на попытку - 1 секунда
        
        Args:
            page: Страница Playwright
        """
        try:
            # Пытаемся закрыть модальное окно с таймаутом 1 секунда
            await asyncio.wait_for(self._close_modal_attempt(page), timeout=1.0)
        except asyncio.TimeoutError:
            logger.debug("Не удалось закрыть модальное окно за 1 секунду, пропускаем")
        except Exception as e:
            logger.debug(f"Ошибка при закрытии модального окна: {e}")
    
    def _get_date_to_from_card(self, card) -> Optional[datetime]:
        """
        Извлечение даты окончания приёма заявок из карточки
        
        Args:
            card: BeautifulSoup элемент карточки
            
        Returns:
            Optional[datetime]: Дата окончания или None
        """
        try:
            time_elem = card.find("time", {"class": "search-results__time"})
            if time_elem:
                # Пробуем использовать атрибут datetime для более точного парсинга
                datetime_attr = time_elem.get("datetime", "")
                if datetime_attr:
                    try:
                        # Парсим ISO формат даты
                        dt_obj = datetime.fromisoformat(datetime_attr.replace('Z', '+00:00'))
                        return dt_obj
                    except:
                        # Если не получилось, парсим из текста
                        date_text = time_elem.get_text().strip()
                        # Парсим формат "28.01.2026 в 08:41" или "28.01.2026"
                        date_match = re.search(r'(\d{2})\.(\d{2})\.(\d{4})', date_text)
                        time_match = re.search(r'(\d{2}):(\d{2})', date_text)
                        if date_match:
                            day, month, year = date_match.groups()
                            if time_match:
                                hour, minute = time_match.groups()
                                return datetime(int(year), int(month), int(day), int(hour), int(minute))
                            else:
                                return datetime(int(year), int(month), int(day))
                else:
                    # Если нет атрибута datetime, парсим из текста
                    date_text = time_elem.get_text().strip()
                    # Парсим формат "28.01.2026 в 08:41" или "28.01.2026"
                    date_match = re.search(r'(\d{2})\.(\d{2})\.(\d{4})', date_text)
                    time_match = re.search(r'(\d{2}):(\d{2})', date_text)
                    if date_match:
                        day, month, year = date_match.groups()
                        if time_match:
                            hour, minute = time_match.groups()
                            return datetime(int(year), int(month), int(day), int(hour), int(minute))
                        else:
                            return datetime(int(year), int(month), int(day))
        except Exception as e:
            logger.debug(f"Ошибка извлечения даты окончания из карточки: {e}")
        return None
    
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
        
        # Компания - очищаем от лишних данных
        company_elem = card.find("div", {"class": "search-results__customer"})
        company = "Не указано"
        if company_elem:
            company_text = company_elem.get_text().replace("\n", "").replace("\t", "").strip()
            # Убираем лишние слова вроде "Организатор" и теги
            company = re.sub(r'Организатор\s*', '', company_text, flags=re.IGNORECASE).strip()
            if not company:
                company = "Не указано"
        tender_data['company'] = company
        
        # Номер тендера
        lot_elem = card.find("div", {"class": "search-results__lot"})
        uniknumber = ""
        if lot_elem:
            lot_text = lot_elem.get_text().replace("\n", "").replace("\t", "")
            numbers = re.findall(r"\d+", lot_text)
            if numbers:
                uniknumber = str(numbers[0])
        tender_data['uniknumber'] = uniknumber
        
        # Название
        subject_elem = card.find("div", {"class": "search-results__subject"})
        name = subject_elem.get_text().replace("\n", "").replace("\t", "").strip() if subject_elem else ""
        tender_data['name'] = name
        
        # Ссылка
        href = ""
        if lot_elem:
            link_elem = lot_elem.find("a")
            if link_elem:
                href_path = link_elem.get("href", "")
                if href_path:
                    if href_path.startswith("http"):
                        href = href_path
                    else:
                        href = "https://www.roseltorg.ru" + href_path
        tender_data['href'] = href
        
        # Цена
        price_elem = card.find("div", {"class": "search-results__sum"})
        price = None
        price_text_display = "Не указана"
        if price_elem:
            p_elem = price_elem.find("p")
            if p_elem:
                price_text = p_elem.get_text().strip()
                if price_text:
                    # Парсим цену с учетом формата "384 936,30 ₽"
                    # Убираем неразрывные пробелы и обычные пробелы (разделители тысяч)
                    price_clean = price_text.replace('\xa0', ' ').replace(' ', '')
                    # Заменяем запятую на точку (десятичный разделитель)
                    price_clean = price_clean.replace(',', '.')
                    # Убираем все кроме цифр и точки
                    price_clean = re.sub(r'[^\d.]', '', price_clean)
                    try:
                        price = float(price_clean)
                        # Форматируем для отображения с запятой как десятичным разделителем
                        price_parts = f"{price:.2f}".split('.')
                        price_int = int(price_parts[0])
                        price_dec = price_parts[1]
                        # Форматируем целую часть с пробелами как разделителями тысяч
                        price_int_str = f"{price_int:,}".replace(',', ' ')
                        price_text_display = f"{price_int_str},{price_dec} руб."
                    except:
                        price_text_display = price_text
        tender_data['sum'] = price
        tender_data['price_display'] = price_text_display
        
        # Дата окончания
        time_elem = card.find("time", {"class": "search-results__time"})
        date_to = None
        date_to_display = "Не указана"
        if time_elem:
            # Пробуем использовать атрибут datetime для более точного парсинга
            datetime_attr = time_elem.get("datetime", "")
            if datetime_attr:
                try:
                    # Парсим ISO формат даты
                    dt_obj = datetime.fromisoformat(datetime_attr.replace('Z', '+00:00'))
                    date_to = dt_obj.strftime("%d.%m.%Y")
                    date_to_display = dt_obj.strftime("%d.%m.%Y %H:%M")
                except:
                    # Если не получилось, парсим из текста
                    date_text = time_elem.get_text().strip()
                    # Парсим формат "28.01.2026 в 08:41" или "28.01.2026"
                    date_match = re.search(r'(\d{2})\.(\d{2})\.(\d{4})', date_text)
                    time_match = re.search(r'(\d{2}):(\d{2})', date_text)
                    if date_match:
                        day, month, year = date_match.groups()
                        date_to = f"{day}.{month}.{year}"
                        if time_match:
                            hour, minute = time_match.groups()
                            date_to_display = f"{day}.{month}.{year} {hour}:{minute}"
                        else:
                            date_to_display = f"{day}.{month}.{year}"
            else:
                # Если нет атрибута datetime, парсим из текста
                date_text = time_elem.get_text().strip()
                # Парсим формат "28.01.2026 в 08:41" или "28.01.2026"
                date_match = re.search(r'(\d{2})\.(\d{2})\.(\d{4})', date_text)
                time_match = re.search(r'(\d{2}):(\d{2})', date_text)
                if date_match:
                    day, month, year = date_match.groups()
                    date_to = f"{day}.{month}.{year}"
                    if time_match:
                        hour, minute = time_match.groups()
                        date_to_display = f"{day}.{month}.{year} {hour}:{minute}"
                    else:
                        date_to_display = f"{day}.{month}.{year}"
        
        tender_data['date_to'] = date_to
        tender_data['date_to_display'] = date_to_display
        
        return tender_data
    
    async def parse(self) -> List[Dict]:
        """
        Основной метод парсинга
        
        Returns:
            List[Dict]: Список найденных тендеров
        """
        logger.info("Запуск парсера Росэлторг")
        
        urls = self._get_urls()
        first_url = urls[0]
        
        page = await self.browser_manager.new_page()
        
        try:
            # Переход на первую страницу
            logger.info(f"Переход на первую страницу: {first_url}")
            await page.goto(first_url, wait_until='commit', timeout=60000)
            
            # Ждем появления первой карточки ИЛИ модального окна
            logger.info("Ожидание появления первой карточки или модального окна...")
            try:
                await page.wait_for_function(
                    '''
                    () => {
                        const card = document.querySelector('div.search-results__item.autoload-post');
                        const modal = document.querySelector('div.MuiBox-root.css-j7qwjs');
                        return card !== null || modal !== null;
                    }
                    ''',
                    timeout=30000
                )
                logger.info("✓ Первая карточка или модальное окно появились в DOM")
            except Exception as e:
                logger.warning(f"⚠ Не дождались появления карточки или модального окна: {e}")
            
            # Ждем 1 секунду для стабилизации
            await page.wait_for_timeout(1000)
            
            # Закрываем модальное окно onboarding, если оно появилось
            await self._close_onboarding_modal(page)
            
            # Получаем HTML и определяем количество страниц
            html_content = await page.content()
            soup = BeautifulSoup(html_content, 'html.parser')
            
            # Парсим карточки на первой странице для определения количества
            cards = soup.find_all("div", {"class": "search-results__item"})
            logger.info(f"Найдено карточек на первой странице: {len(cards)}")
            
            # Собираем все карточки со всех страниц
            # Ограничиваем до 30 страниц
            all_tenders = []
            page_num = 1
            max_pages = 20  # Ограничение до 30 страниц
            
            while page_num <= max_pages:
                logger.info(f"\n{'='*50}")
                logger.info(f"Обработка страницы {page_num} из {max_pages}")
                logger.info(f"{'='*50}")
                
                # Если это не первая страница, переходим на неё
                if page_num > 1:
                    # Заменяем page=1 на page={page_num} в URL
                    page_url = first_url.replace("page=1", f"page={page_num}")
                    logger.info(f"Переход на страницу {page_num}: {page_url}")
                    await page.goto(page_url, wait_until='commit', timeout=60000)
                    
                    # Ждем появления первой карточки ИЛИ модального окна
                    logger.info("Ожидание появления первой карточки или модального окна...")
                    try:
                        await page.wait_for_function(
                            '''
                            () => {
                                const card = document.querySelector('div.search-results__item.autoload-post');
                                const modal = document.querySelector('div.MuiBox-root.css-j7qwjs');
                                return card !== null || modal !== null;
                            }
                            ''',
                            timeout=30000
                        )
                        logger.info("✓ Первая карточка или модальное окно появились в DOM")
                    except Exception as e:
                        logger.warning(f"⚠ Не дождались появления карточки или модального окна: {e}")
                    
                    # Ждем 1 секунду для стабилизации
                    await page.wait_for_timeout(1000)
                    
                    # Закрываем модальное окно onboarding, если оно появилось
                    await self._close_onboarding_modal(page)
                    
                    # Обновляем HTML
                    html_content = await page.content()
                    soup = BeautifulSoup(html_content, 'html.parser')
                
                # Парсим карточки на текущей странице
                cards = soup.find_all("div", {"class": "search-results__item"})
                logger.info(f"Найдено карточек на странице {page_num}: {len(cards)}")
                
                # Если карточек нет, прекращаем парсинг
                if not cards or len(cards) == 0:
                    logger.info(f"На странице {page_num} карточек не найдено. Парсинг завершен.")
                    break
                
                # Проверяем дату окончания приёма заявок для каждой карточки по порядку
                current_date = datetime.now().date()
                should_continue = True
                page_tenders = []
                
                for i, card in enumerate(cards, 1):
                    try:
                        # Проверяем дату окончания приёма заявок перед парсингом
                        date_to_obj = self._get_date_to_from_card(card)
                        if date_to_obj:
                            date_to_only = date_to_obj.date()
                            logger.debug(f"Дата окончания карточки {i} на странице {page_num}: {date_to_only}")
                            
                            # Если дата окончания меньше текущей даты, прекращаем парсинг
                            if date_to_only < current_date:
                                logger.info(f"Дата окончания приёма заявок карточки {i} ({date_to_only}) меньше текущей даты ({current_date}). Прекращаем парсинг.")
                                should_continue = False
                                break  # Прекращаем обработку карточек на этой странице
                        
                        # Парсим карточку
                        tender_data = self._parse_card(card)
                        all_tenders.append(tender_data)
                        page_tenders.append(tender_data)
                    except Exception as e:
                        logger.error(f"Ошибка при парсинге карточки: {e}")
                        continue
                
                logger.info(f"✓ Страница {page_num}: обработано {len(page_tenders)} тендеров")
                
                # Если не должны продолжать (дата окончания меньше текущей), выходим
                if not should_continue:
                    break
                
                # Переходим к следующей странице
                page_num += 1
                
                # Небольшая пауза между страницами
                await page.wait_for_timeout(2000)
            
            logger.info(f"\n✓ Всего успешно распарсено карточек: {len(all_tenders)}")
            return all_tenders
            
        finally:
            await page.close()
