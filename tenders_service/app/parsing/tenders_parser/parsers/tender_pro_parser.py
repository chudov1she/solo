"""
Парсер для площадки Tender.pro
"""
import re
import logging
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from bs4 import BeautifulSoup
from playwright.async_api import Page

from ..utils.date_utils import MONTHS

logger = logging.getLogger(__name__)


class TenderProParser:
    """Парсер для площадки Tender.pro"""
    
    def __init__(self, browser_manager, black_list: List[str] = None, white_list: List[str] = None, days_back: int = 1):
        """
        Инициализация парсера Tender.pro
        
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
        self.platform = "Tender.pro"
        # Базовый URL без параметра page (для первой страницы)
        self.base_url = "https://www.tender.pro/api/tenders/list?sid=&good_name=&is_nelikvid=&is_multi_currency=&tender_name=&dateb=&datee=&dateb2=&datee2=&tender_type=100&company_name=&tender_state=1&tender_show_own=0&tender_id=&tender_interest_type=&country=1&region=0_0&basis=0&mode=&okved=&tender_invited=&tender_promoter=1&tender_officer=0&company_id=&filter_reset=&by=25&order=3"
    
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
        Парсинг даты из различных форматов
        
        Args:
            date_text: Текст даты (может быть "DD.MM.YYYY" или "DD.MM.YYYY HH:MM")
            
        Returns:
            Optional[datetime]: Объект datetime или None
        """
        if not date_text:
            return None
        
        date_text = date_text.strip()
        
        # Формат "DD.MM.YYYY HH:MM"
        datetime_match = re.search(r'(\d{2})\.(\d{2})\.(\d{4})\s+(\d{2}):(\d{2})', date_text)
        if datetime_match:
            try:
                day, month, year, hour, minute = datetime_match.groups()
                return datetime(int(year), int(month), int(day), int(hour), int(minute))
            except:
                pass
        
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
            card: BeautifulSoup элемент карточки (tr с классом table-stat__row)
            
        Returns:
            Optional[Dict]: Данные тендера или None если не подходит по дате
        """
        try:
            # Пропускаем строки-баннеры
            if 'table-stat__row-banner' in card.get('class', []):
                return None
            
            # Номер тендера (td.tender__id)
            id_elem = card.find("td", {"class": "tender__id"})
            if not id_elem:
                logger.warning("Не найден ID тендера")
                return None
            uniknumber = id_elem.get_text().strip()
            
            # Название и ссылка (td.tender__name > a)
            name_elem = card.find("td", {"class": "tender__name"})
            if not name_elem:
                logger.warning("Не найдено название тендера")
                return None
            
            name = ""
            href = ""
            link_elem = name_elem.find("a", {"class": "link"})
            if link_elem:
                name = link_elem.get_text().strip()
                href_path = link_elem.get("href", "")
                if href_path:
                    if href_path.startswith("http"):
                        href = href_path
                    else:
                        href = "https://www.tender.pro/" + href_path.lstrip("/")
            
            if not name:
                name = "Не указано"
            
            # Дата создания - это 3-й td (индекс 2) после tender__id и tender__name
            # Структура: tender__id, tender__name, дата_создания, tender__untill, tender__close-date, tender__status, tender__company
            tds = card.find_all("td")
            date_from_obj = None
            
            # Берем 3-й td (индекс 2) - это дата создания
            if len(tds) > 2:
                date_td = tds[2]  # 3-й td (индекс 2) - это дата создания
                date_from_text = date_td.get_text().strip()
                if date_from_text:
                    date_from_obj = self._parse_date(date_from_text)
            
            if not date_from_obj:
                logger.warning(f"Не удалось распарсить дату создания для тендера {uniknumber}")
                return None
            
            # Проверяем, входит ли дата публикации в диапазон days_back (только нижняя граница)
            # Будущие даты тоже учитываются
            today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
            date_from_limit = today - timedelta(days=self.days_back)
            
            # Если дата публикации раньше нижней границы, пропускаем
            if date_from_obj.date() < date_from_limit.date():
                logger.debug(f"Тендер '{name}' пропущен: дата публикации {date_from_obj.date()} раньше {date_from_limit.date()}")
                return None
            
            # Дата окончания приема заявок (td.tender__untill)
            until_elem = card.find("td", {"class": "tender__untill"})
            date_to_obj = None
            date_to_text = ""
            if until_elem:
                date_to_text = until_elem.get_text().strip()
                # Парсим формат "DD.MM.YYYY HH:MM" или "DD.MM.YYYY"
                date_to_obj = self._parse_date(date_to_text)
            
            date_to = None
            date_to_display = "Не указана"
            if date_to_obj:
                date_to = date_to_obj.strftime("%d.%m.%Y")
                # Пробуем извлечь время из текста
                if date_to_text:
                    time_match = re.search(r'(\d{2}):(\d{2})', date_to_text)
                    if time_match:
                        hour, minute = time_match.groups()
                        date_to_display = f"{date_to} {hour}:{minute}"
                    else:
                        date_to_display = date_to
                else:
                    date_to_display = date_to
            
            # Заказчик (td.tender__company > a)
            company = "Не указано"
            company_elem = card.find("td", {"class": "tender__company"})
            if company_elem:
                company_link = company_elem.find("a")
                if company_link:
                    company = company_link.get_text().strip()
                else:
                    company = company_elem.get_text().strip()
            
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
    
    def _get_page_url(self, page_num: int) -> str:
        """
        Формирование URL для страницы
        
        Args:
            page_num: Номер страницы (1, 2, 3, ...)
            
        Returns:
            str: URL с правильным параметром page
        """
        if page_num == 1:
            # Первая страница - без параметра page
            return self.base_url
        else:
            # Вторая страница = page=1, третья = page=2, и т.д.
            page_param = page_num - 1
            return f"{self.base_url}&page={page_param}"
    
    def _get_date_from_card(self, card) -> Optional[datetime]:
        """
        Извлечение даты из карточки (индекс 2 - 3-й td)
        
        Args:
            card: BeautifulSoup элемент карточки
            
        Returns:
            Optional[datetime]: Дата или None
        """
        try:
            tds = card.find_all("td")
            if len(tds) > 2:
                date_td = tds[2]  # 3-й td (индекс 2) - это дата создания
                date_from_text = date_td.get_text().strip()
                if date_from_text:
                    return self._parse_date(date_from_text)
        except Exception as e:
            logger.debug(f"Ошибка извлечения даты из карточки: {e}")
        return None
    
    async def parse(self) -> List[Dict]:
        """
        Основной метод парсинга
        
        Returns:
            List[Dict]: Список найденных тендеров
        """
        logger.info("Запуск парсера Tender.pro")
        
        page = await self.browser_manager.new_page()
        
        try:
            all_tenders = []
            today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
            date_from_limit = (today - timedelta(days=self.days_back)).date()  # нижняя граница: вчера при days_back=1
            page_num = 1
            should_continue = True
            
            while should_continue:
                # Формируем URL для текущей страницы
                url = self._get_page_url(page_num)
                logger.info(f"\n{'='*50}")
                logger.info(f"Обработка страницы {page_num}")
                logger.info(f"URL: {url}")
                logger.info(f"{'='*50}")
                
                # Переход на страницу
                await page.goto(url, wait_until='domcontentloaded', timeout=60000)
                
                # Ждем появления таблицы
                logger.info("Ожидание появления таблицы...")
                try:
                    await page.wait_for_selector('table.search-page__table tbody tr.table-stat__row', timeout=30000)
                    logger.info("✓ Таблица появилась в DOM")
                except Exception as e:
                    logger.warning(f"⚠ Таблица не появилась: {e}")
                    # Если таблица не появилась, возможно, страница пустая - прекращаем парсинг
                    break
                
                # Ждем немного для стабилизации
                await page.wait_for_timeout(3000)
                
                # Получаем HTML
                html_content = await page.content()
                soup = BeautifulSoup(html_content, 'html.parser')
                
                # Находим таблицу
                table = soup.find("table", {"class": re.compile("search-page__table")})
                if not table:
                    logger.warning(f"Таблица не найдена на странице {page_num}")
                    break
                
                tbody = table.find("tbody")
                if not tbody:
                    logger.warning(f"Tbody не найдено на странице {page_num}")
                    break
                
                # Находим все карточки (пропускаем заголовок и баннеры)
                all_rows = tbody.find_all("tr", {"class": "table-stat__row"})
                # Фильтруем только строки с данными (не заголовки, не баннеры)
                cards = [row for row in all_rows if row.find("td", {"class": "tender__id"})]
                logger.info(f"Найдено карточек на странице {page_num}: {len(cards)}")
                
                if not cards:
                    logger.info(f"На странице {page_num} нет карточек. Прекращаем парсинг.")
                    break
                
                # Парсим карточки на текущей странице, проверяя дату каждой по порядку
                page_tenders = []
                for i, card in enumerate(cards, 1):
                    logger.debug(f"Парсинг карточки {i}/{len(cards)} на странице {page_num}")
                    
                    # Проверяем дату карточки (индекс 2) перед парсингом
                    card_date = self._get_date_from_card(card)
                    if card_date:
                        card_date_only = card_date.date()
                        logger.debug(f"Дата карточки {i} на странице {page_num}: {card_date_only}")
                        
                        # Прекращаем парсинг, когда дата публикации раньше нижней границы (вчера при days_back=1)
                        if card_date_only < date_from_limit:
                            logger.info(f"Дата карточки {i} ({card_date_only}) раньше границы ({date_from_limit}). Прекращаем парсинг.")
                            should_continue = False
                            break  # Прекращаем обработку карточек на этой странице
                    
                    # Парсим карточку
                    tender_data = self._parse_card(card)
                    if tender_data:
                        # Проверяем, нет ли дубликата по uniknumber
                        if not any(t.get('uniknumber') == tender_data['uniknumber'] for t in all_tenders):
                            all_tenders.append(tender_data)
                            page_tenders.append(tender_data)
                        else:
                            logger.debug(f"Тендер {tender_data['uniknumber']} уже добавлен, пропускаем")
                
                logger.info(f"✓ Страница {page_num}: обработано {len(page_tenders)} новых тендеров")
                
                # Если не должны продолжать (дата меньше текущей), выходим
                if not should_continue:
                    break
                
                # Переходим к следующей странице
                page_num += 1
                
                # Защита от бесконечного цикла (максимум 100 страниц)
                if page_num > 100:
                    logger.warning("Достигнут лимит страниц (100). Прекращаем парсинг.")
                    break
            
            logger.info(f"\n{'='*50}")
            logger.info(f"✓ Парсинг завершен. Всего обработано страниц: {page_num - 1}")
            logger.info(f"✓ Всего найдено уникальных тендеров: {len(all_tenders)}")
            logger.info(f"{'='*50}")
            return all_tenders
            
        except Exception as e:
            logger.error(f"Ошибка при парсинге Tender.pro: {e}", exc_info=True)
            return []
        finally:
            await page.close()
