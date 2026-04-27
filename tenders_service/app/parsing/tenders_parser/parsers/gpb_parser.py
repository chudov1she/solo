"""
Парсер для площадки ГПБ (Газпромбанк)
"""
import re
import logging
from typing import List, Dict, Optional, Tuple
from datetime import datetime, timedelta
from bs4 import BeautifulSoup
from playwright.async_api import Page

from ..utils.date_utils import MONTHS

logger = logging.getLogger(__name__)


class GPBParser:
    """Парсер для площадки ГПБ"""
    
    def __init__(self, browser_manager, black_list: List[str] = None, white_list: List[str] = None, days_back: int = 1):
        """
        Инициализация парсера ГПБ
        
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
        self.platform = "ГПБ"
        self.base_url = "https://new.etpgpb.ru/procedures/"
    
    def _parse_price_text(self, price_text: str) -> Tuple[Optional[float], str]:
        """
        Парсинг цены из текста
        
        Args:
            price_text: Текст с ценой
            
        Returns:
            tuple: (цена как float или None, текст для отображения)
        """
        if not price_text:
            return None, "Не указана"
        
        # Формат: "20 762,63 ₽" или "6 050 112,19 ₽" или "34 600 ₽" - пробелы как разделители тысяч, запятая как разделитель десятичных
        
        # Удаляем все символы кроме цифр, пробелов и запятых
        price_clean = re.sub(r'[^\d\s,]', '', price_text)
        
        # Убираем пробелы (разделители тысяч)
        price_clean = price_clean.replace(' ', '').replace('\xa0', '').replace('\u00a0', '')
        
        # Запятую заменяем на точку (десятичный разделитель), если она есть
        if ',' in price_clean:
            price_clean = price_clean.replace(',', '.')
        
        try:
            price = float(price_clean)
            # Форматируем для отображения (разделитель тысяч - пробел)
            price_text_display = f"{int(price):,} руб.".replace(',', ' ')
            return price, price_text_display
        except (ValueError, AttributeError):
            return None, price_text
    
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
    
    def _get_urls(self) -> List[str]:
        """
        Генерация URL для парсинга на основе дат
        
        Returns:
            List[str]: Список URL (пока один URL для первой страницы)
        """
        # Вычисляем даты
        # days_back - количество дней назад:
        #   0 = только сегодня
        #   1 = вчера и сегодня
        #   7 = последние 7 дней включая сегодня
        today = datetime.now()
        date_from = today - timedelta(days=self.days_back)
        date_to = today
        
        # Форматируем даты в DD.MM.YYYY
        date_from_str = date_from.strftime("%d.%m.%Y")
        date_to_str = date_to.strftime("%d.%m.%Y")
        
        # Формируем URL для первой страницы
        url = (
            f"{self.base_url}?page=1&per=20"
            f"&procedure%5Bpublished_from%5D={date_from_str}"
            f"&procedure%5Bpublished_to%5D={date_to_str}"
            f"&procedure%5Bstage%5D%5B0%5D=accepting"
            f"&sort=by_relevance"
        )
        
        return [url]
    
    def _parse_card(self, card) -> Dict:
        """
        Парсинг одной карточки тендера
        
        Args:
            card: BeautifulSoup элемент карточки
            
        Returns:
            dict: Данные тендера
        """
        article = card.find("article", {"class": "proceduresCard"})
        if not article:
            article = card
        
        tender_data = {}
        tender_data['platform'] = self.platform
        
        # Номер
        number_link = article.find("a", {"class": "cardHeader__infoItem"})
        uniknumber = ""
        if number_link:
            link_text = number_link.get_text().strip()
            number_match = re.search(r'№\s*(\d+)', link_text)
            if number_match:
                uniknumber = number_match.group(1)
        tender_data['uniknumber'] = uniknumber
        
        # Название и ссылка
        name_link = article.find("a", {"class": "vTitle--1"})
        name = ""
        href = ""
        if name_link:
            name = name_link.get_text().strip()
            href = name_link.get("href", "")
            if href and not href.startswith("http"):
                href = f"https://new.etpgpb.ru{href}"
        tender_data['name'] = name
        tender_data['href'] = href
        
        # Заказчик
        company = "Не указано"
        card_body = article.find("div", {"class": "cardBody"})
        if card_body:
            info_items = card_body.find_all("div", {"class": "cardBody__infoItem"})
            for item in info_items:
                label = item.find("div", {"class": "vTxt--faint2Weak"})
                if label and "Заказчик" in label.get_text():
                    value_elem = item.find("div", {"class": "cardBody__truncate"})
                    if value_elem:
                        company = value_elem.get_text().strip()
                        break
        tender_data['company'] = company
        
        # Цена - ищем в разных местах
        price = None
        price_text_display = "Не указана"
        
        # Метод 1: Ищем в элементе cardBody__price
        price_elem = article.find("div", {"class": "cardBody__price"})
        if price_elem:
            price_text = price_elem.get_text().strip()
            if price_text and "Цена не указана" not in price_text:
                price, price_text_display = self._parse_price_text(price_text)
        
        # Метод 2: Если не нашли, ищем в cardBody__infoItem с метками "Стоимость работ", "Цена", "Начальная цена"
        if price is None:
            card_body = article.find("div", {"class": "cardBody"})
            if card_body:
                info_items = card_body.find_all("div", {"class": "cardBody__infoItem"})
                for item in info_items:
                    label = item.find("div", {"class": "vTxt--faint2Weak"})
                    if label:
                        label_text = label.get_text().strip().lower()
                        # Ищем метки, связанные с ценой
                        if any(keyword in label_text for keyword in ["стоимость работ", "цена", "начальная цена", "стоимость"]):
                            value_elem = item.find("div", {"class": "cardBody__truncate"})
                            if not value_elem:
                                # Пробуем найти значение в других местах
                                value_elem = item.find("div", recursive=False)
                            if value_elem:
                                price_text = value_elem.get_text().strip()
                                if price_text and "не указана" not in price_text.lower():
                                    price, price_text_display = self._parse_price_text(price_text)
                                    if price is not None:
                                        break
        
        # Метод 3: Если все еще не нашли, ищем любые числа с символом рубля в тексте карточки
        if price is None:
            card_text = article.get_text()
            # Ищем паттерн: число с пробелами + символ рубля (₽ или руб)
            price_match = re.search(r'(\d+(?:\s+\d+)*)\s*[₽руб]', card_text)
            if price_match:
                price_text = price_match.group(1)
                price, price_text_display = self._parse_price_text(price_text)
        
        tender_data['sum'] = price
        tender_data['price_display'] = price_text_display
        
        # Дата окончания
        date_to = None
        date_to_display = "Не указана"
        date_elem = article.find("div", {"class": "procedureDateExpired__value"})
        if date_elem:
            date_container = date_elem.find_parent("div", {"class": "procedureDateExpired"})
            if date_container:
                label = date_container.find("div", {"class": "vTxt--faint2Weak"})
                if label and "Подача заявок до" in label.get_text():
                    date_text = date_elem.get_text().strip()
                    date_to_display = date_text
                    # Конвертируем в формат DD.MM.YYYY
                    date_match = re.search(r'(\d+)\s+(\w+)\s+(\d{4})', date_text)
                    if date_match:
                        day, month_ru, year = date_match.groups()
                        month = MONTHS.get(month_ru.lower(), '01')
                        date_to = f"{day}.{month}.{year}"
        tender_data['date_to'] = date_to
        tender_data['date_to_display'] = date_to_display
        
        return tender_data
    
    def _get_first_card_signature(self, html_content: str) -> Optional[str]:
        """
        Извлекает подпись первой карточки для отслеживания изменений
        
        Args:
            html_content: HTML содержимое страницы
            
        Returns:
            str: Подпись первой карточки или None
        """
        soup = BeautifulSoup(html_content, 'html.parser')
        first_card = soup.find("div", {"class": "proceduresList__item"})
        if first_card:
            try:
                card_data = self._parse_card(first_card)
                # Используем номер тендера как уникальный идентификатор
                signature = card_data.get('uniknumber', '') or card_data.get('name', '')[:50]
                return signature
            except:
                return None
        return None
    
    def _extract_counter_value(self, html_content: str) -> Optional[int]:
        """
        Извлекает значение счетчика предложений из HTML
        
        Args:
            html_content: HTML содержимое страницы
            
        Returns:
            int: Количество предложений или None
        """
        soup = BeautifulSoup(html_content, 'html.parser')
        counter_div = soup.find("div", {"class": "proceduresSection__proceduresCounter"})
        if counter_div:
            counter_text_div = counter_div.find("div", {"class": "vTxt"})
            if counter_text_div:
                counter_text = counter_text_div.get_text().strip()
                match = re.search(r'(\d+(?:\s+\d+)*)', counter_text)
                if match:
                    # Убираем все пробелы (обычные и неразрывные \xa0)
                    number_str = match.group(1).replace(' ', '').replace('\xa0', '').replace('\u00a0', '')
                    return int(number_str)
        return None
    
    async def _scroll_and_monitor(self, page: Page) -> bool:
        """
        Плавный скролл страницы с отслеживанием изменений первой карточки
        
        Args:
            page: Страница браузера
            
        Returns:
            bool: True если карточка изменилась, False если достигнут конец страницы или таймаут
        """
        # Получаем начальное значение первой карточки
        html_content = await page.content()
        initial_signature = self._get_first_card_signature(html_content)
        logger.debug(f"Начальная подпись первой карточки: {initial_signature}")
        
        # Пошаговый скролл с проверкой первой карточки
        max_scroll_height = 0
        start_time = datetime.now()
        timeout_seconds = 10  # Максимум 10 секунд на ожидание изменений
        check_interval = 50  # Проверяем каждые 50ms
        
        while True:
            # Проверяем таймаут
            elapsed = (datetime.now() - start_time).total_seconds()
            if elapsed >= timeout_seconds:
                logger.info(f"Таймаут ожидания изменений ({timeout_seconds} секунд). Продолжаем без изменений.")
                return False
            
            # Получаем текущую высоту страницы
            current_height = await page.evaluate("document.body.scrollHeight")
            current_scroll = await page.evaluate("window.pageYOffset || document.documentElement.scrollTop")
            
            # Если достигли конца страницы
            if current_scroll + 100 >= current_height:
                logger.debug("Достигнут конец страницы")
                return False
            
            # Скроллим на один шаг
            await page.evaluate("window.scrollBy(0, 50)")
            await page.wait_for_timeout(check_interval)  # Небольшая задержка для плавности
            
            # Проверяем первую карточку
            current_html = await page.content()
            current_signature = self._get_first_card_signature(current_html)
            
            # Если подпись изменилась, значит контент обновился
            if current_signature and current_signature != initial_signature:
                logger.info(f"Первая карточка изменилась: {initial_signature} → {current_signature}")
                return True
            
            # Защита от бесконечного цикла
            if current_height > max_scroll_height:
                max_scroll_height = current_height
            else:
                # Если высота не меняется, возможно достигли конца
                if current_scroll + 200 >= current_height:
                    return False
    
    async def parse(self) -> List[Dict]:
        """
        Основной метод парсинга
        
        Returns:
            List[Dict]: Список найденных тендеров
        """
        logger.info(f"Запуск парсера {self.platform}")
        
        # Получаем URL для парсинга
        urls = self._get_urls()
        if not urls:
            logger.warning("URL для парсинга не найдены")
            return []
        
        # Создаем страницу
        page = await self.browser_manager.new_page()
        tenders = []
        
        try:
            # Переходим на первую страницу
            first_url = urls[0]
            logger.info(f"Переход на первую страницу: {first_url}")
            await page.goto(first_url, wait_until='domcontentloaded', timeout=60000)
            
            # Ждем появления первой карточки
            logger.info("Ожидание появления карточек...")
            try:
                await page.wait_for_selector("div.proceduresList__item", timeout=30000)
                logger.info("✓ Карточки появились в DOM")
            except Exception as e:
                logger.warning(f"⚠ Карточки не появились: {e}")
                return []
            
            # Скроллим с отслеживанием изменений
            logger.info("Прокручиваем страницу с отслеживанием обновлений...")
            card_changed = await self._scroll_and_monitor(page)
            
            # Если карточка изменилась, ждем 3 секунды для полной загрузки
            if card_changed:
                logger.info("Ждем 3 секунды для полной загрузки обновленного контента...")
                await page.wait_for_timeout(3000)
            
            logger.info("✓ Скролл завершен")
            
            # После обработки первой страницы вычисляем общее количество страниц
            logger.info("Вычисление общего количества страниц...")
            
            # Ждем появления счетчика предложений
            try:
                await page.wait_for_selector("div.proceduresSection__proceduresCounter", timeout=10000)
                logger.info("✓ Счетчик найден")
            except:
                logger.warning("⚠ Счетчик предложений не найден")
            
            # Если карточки обновились, то и счетчик уже должен быть актуальным
            # Читаем значение сразу без дополнительной прокрутки и ожидания
            html_content = await page.content()
            total_procedures = self._extract_counter_value(html_content)
            
            if total_procedures is not None:
                logger.info(f"✓ Найдено значение: {total_procedures} предложений")
                
                # Вычисляем количество страниц (20 предложений на страницу)
                items_per_page = 20
                total_pages = (total_procedures + items_per_page - 1) // items_per_page  # Округление вверх
                logger.info(f"✓ Вычислено страниц: {total_pages} (из {total_procedures} предложений по {items_per_page} на странице)")
            else:
                logger.warning("⚠ Не удалось определить количество предложений")
                total_pages = 1
            
            # Обрабатываем все страницы
            page_num = 1
            while page_num <= total_pages:
                logger.info(f"\n{'='*50}")
                logger.info(f"Обработка страницы {page_num} из {total_pages}")
                logger.info(f"{'='*50}")
                
                # Если это не первая страница, переходим на неё
                if page_num > 1:
                    # Формируем URL для текущей страницы
                    url_parts = first_url.split('&')
                    url_parts[0] = url_parts[0].replace('page=1', f'page={page_num}')
                    page_url = '&'.join(url_parts)
                    
                    logger.info(f"Переход на страницу {page_num}: {page_url}")
                    await page.goto(page_url, wait_until='domcontentloaded', timeout=60000)
                    
                    # Ждем появления первой карточки
                    logger.info("Ожидание появления карточек...")
                    try:
                        await page.wait_for_selector("div.proceduresList__item", timeout=30000)
                        logger.info("✓ Карточки появились в DOM")
                    except Exception as e:
                        logger.warning(f"⚠ Карточки не появились: {e}")
                
                # Скроллим с отслеживанием изменений
                logger.info("Прокручиваем страницу с отслеживанием обновлений...")
                card_changed = await self._scroll_and_monitor(page)
                
                # Если карточка изменилась, ждем 3 секунды для полной загрузки
                if card_changed:
                    logger.info("Ждем 3 секунды для полной загрузки обновленного контента...")
                    await page.wait_for_timeout(3000)
                
                logger.info("✓ Скролл завершен")
                
                # Получаем HTML текущей страницы
                html_content = await page.content()
                soup = BeautifulSoup(html_content, 'html.parser')
                
                # Парсим карточки на текущей странице
                cards = soup.find_all("div", {"class": "proceduresList__item"})
                logger.info(f"Найдено карточек на странице: {len(cards)}")
                
                if not cards:
                    logger.warning(f"⚠ На странице {page_num} карточки не найдены")
                    page_num += 1
                    continue
                
                # Парсим каждую карточку на странице
                page_tenders = []
                for card_idx, card in enumerate(cards, 1):
                    try:
                        tender_data = self._parse_card(card)
                        page_tenders.append(tender_data)
                        tenders.append(tender_data)
                    except Exception as e:
                        logger.error(f"Ошибка при парсинге карточки {card_idx} на странице {page_num}: {e}")
                        continue
                
                logger.info(f"✓ Страница {page_num}: обработано {len(page_tenders)} карточек")
                
                # Переходим к следующей странице
                page_num += 1
            
            logger.info(f"\n{'='*50}")
            logger.info(f"Парсинг завершен. Всего найдено тендеров: {len(tenders)}")
            logger.info(f"{'='*50}")
            
            return tenders
            
        except Exception as e:
            logger.error(f"Ошибка при парсинге: {e}", exc_info=True)
            return tenders
        finally:
            # Страница будет закрыта менеджером браузера
            pass
