"""
Парсер для площадки ВЭБ.РФ
"""
import re
import logging
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from bs4 import BeautifulSoup
from playwright.async_api import Page

logger = logging.getLogger(__name__)


class VebRfParser:
    """Парсер для площадки ВЭБ.РФ"""
    
    def __init__(self, browser_manager, black_list: List[str] = None, white_list: List[str] = None, days_back: int = 1):
        """
        Инициализация парсера ВЭБ.РФ
        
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
        self.platform = "ВЭБ.РФ"
        self.base_urls = [
            "https://xn--90ab5f.xn--p1ai/zakupki/?search=%D1%81%D1%82%D0%BE%D0%B8%D0%BC%D0%BE%D1%81%D1%82%D0%B8",
            "https://xn--90ab5f.xn--p1ai/zakupki/?search=%D0%BE%D1%86%D0%B5%D0%BD%D0%BA%D0%B5",
            "https://xn--90ab5f.xn--p1ai/zakupki/?search=%D0%BE%D1%86%D0%B5%D0%BD%D0%BA%D0%B8"
        ]
    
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
            date_text = date_text.strip().replace("\n", "").replace("\t", "").replace(" ", "")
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
            card: BeautifulSoup элемент карточки (div.procurement-item)
            
        Returns:
            Optional[Dict]: Данные тендера или None если не подходит
        """
        try:
            # Компания - всегда "ВЭБ РФ"
            company = "ВЭБ РФ"
            
            # Дата публикации (div.procurement-item__date)
            date_elem = card.find("div", {"class": "procurement-item__date"})
            if not date_elem:
                return None
            
            date_from_text = date_elem.get_text().strip().replace("\n", "").replace("\t", "").replace(" ", "")
            date_from_obj = self._parse_date(date_from_text)
            
            if not date_from_obj:
                logger.warning(f"Не удалось распарсить дату публикации: {date_from_text}")
                return None
            
            # Проверяем, входит ли дата публикации в диапазон days_back (только нижняя граница)
            # Будущие даты тоже учитываются
            today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
            date_from_limit = today - timedelta(days=self.days_back)
            
            # Если дата публикации раньше нижней границы, пропускаем
            if date_from_obj.date() < date_from_limit.date():
                logger.debug(f"Тендер пропущен: дата публикации {date_from_obj.date()} раньше {date_from_limit.date()}")
                return None
            
            # Дата окончания = дата публикации + 14 дней
            date_to_obj = date_from_obj + timedelta(days=14)
            date_to = date_to_obj.strftime("%d.%m.%Y")
            date_to_display = date_to
            
            # Уникальный номер (span.procurement-item__title) - формат "0013-070201"
            title_elem = card.find("span", {"class": "procurement-item__title"})
            uniknumber = None
            if title_elem:
                title_text = title_elem.get_text().strip()
                numbers = re.findall(r'\d+-\d+', title_text)
                if numbers:
                    uniknumber = numbers[0]
            
            # Ссылка (div.procurement-item__bottom_left > a или div.procurement-item__bottom_right > a)
            href = ""
            bottom_left = card.find("div", {"class": "procurement-item__bottom_left"})
            if bottom_left:
                link_elem = bottom_left.find("a")
                if link_elem:
                    href_path = link_elem.get("href", "")
                    if href_path:
                        if href_path.startswith("http"):
                            href = href_path
                        else:
                            href = "https://xn--90ab5f.xn--p1ai/" + href_path.lstrip("/")
            
            if not href:
                bottom_right = card.find("div", {"class": "procurement-item__bottom_right"})
                if bottom_right:
                    link_elem = bottom_right.find("a")
                    if link_elem:
                        href_path = link_elem.get("href", "")
                        if href_path:
                            if href_path.startswith("http"):
                                href = href_path
                            else:
                                href = "https://xn--90ab5f.xn--p1ai/" + href_path.lstrip("/")
            
            # Название (div.procurement-item__text)
            name_elem = card.find("div", {"class": "procurement-item__text"})
            name = ""
            if name_elem:
                name = name_elem.get_text().strip().replace("\n", "").replace("\t", "").replace("  ", " ")
                # Убираем лишние пробелы
                name = re.sub(r'\s+', ' ', name).strip()
            
            if not name:
                name = "Не указано"
            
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
            logger.error(f"Ошибка парсинга карточки ВЭБ.РФ: {e}")
            return None
    
    async def parse(self) -> List[Dict]:
        """
        Основной метод парсинга
        
        Returns:
            List[Dict]: Список распарсенных тендеров
        """
        logger.info("Запуск парсера ВЭБ.РФ")
        
        page = await self.browser_manager.new_page()
        all_tenders = []
        
        try:
            for i, url in enumerate(self.base_urls, 1):
                logger.info(f"\n{'='*50}")
                logger.info(f"Обработка страницы {i} из {len(self.base_urls)}")
                logger.info(f"{'='*50}")
                logger.info(f"Переход на страницу: {url}")
                
                await page.goto(url, wait_until='domcontentloaded', timeout=60000)
                
                # Ждем загрузки списка закупок
                try:
                    await page.wait_for_selector('div.procurement-list', timeout=30000)
                    logger.info("✓ Страница загружена")
                except Exception as e:
                    logger.warning(f"⚠ Не удалось загрузить список закупок на странице {i}: {e}")
                    continue
                
                # Получаем HTML
                html_content = await page.content()
                soup = BeautifulSoup(html_content, 'html.parser')
                
                # Находим список закупок
                procurement_list = soup.find("div", {"class": "procurement-list"})
                if not procurement_list:
                    logger.warning(f"Не найден список закупок на странице {i}")
                    continue
                
                cards = procurement_list.find_all("div", {"class": "procurement-item"})
                logger.info(f"Найдено карточек на странице {i}: {len(cards)}")
                
                if not cards:
                    continue
                
                # Проверяем первую карточку - если её дата публикации раньше нужного диапазона,
                # то нет смысла парсить остальные (список отсортирован от новых к старым)
                first_card_date_elem = cards[0].find("div", {"class": "procurement-item__date"})
                if first_card_date_elem:
                    first_date_text = first_card_date_elem.get_text().strip().replace("\n", "").replace("\t", "").replace(" ", "")
                    first_date_obj = self._parse_date(first_date_text)
                    
                    if first_date_obj:
                        today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
                        date_from_limit = today - timedelta(days=self.days_back)
                        
                        if first_date_obj.date() < date_from_limit.date():
                            logger.info(f"  Первая карточка имеет дату {first_date_obj.date()}, что раньше {date_from_limit.date()}. Пропускаем страницу {i}.")
                            continue
                
                for j, card in enumerate(cards, 1):
                    tender_data = self._parse_card(card)
                    if tender_data:
                        all_tenders.append(tender_data)
                        logger.debug(f"  [{i}-{j}] Добавлен тендер: {tender_data.get('name')[:50]}...")
                    else:
                        # Если карточка не прошла фильтрацию по дате, остальные тоже не пройдут
                        # (список отсортирован от новых к старым)
                        if j == 1:
                            # Первая карточка не прошла - пропускаем остальные
                            logger.info(f"  Первая карточка не прошла фильтрацию. Пропускаем остальные на странице {i}.")
                            break
                
                # Небольшая пауза между страницами
                await page.wait_for_timeout(1000)
            
            logger.info(f"\n✓ Всего успешно распарсено тендеров: {len(all_tenders)}")
            return all_tenders
        finally:
            await page.close()
