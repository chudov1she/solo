"""
Парсер для площадки ЛСР
"""
import re
import logging
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from bs4 import BeautifulSoup
from playwright.async_api import Page

from ..utils.date_utils import MONTHS

logger = logging.getLogger(__name__)


class LsrParser:
    """Парсер для площадки ЛСР"""
    
    def __init__(self, browser_manager, black_list: List[str] = None, white_list: List[str] = None, days_back: int = 1):
        """
        Инициализация парсера ЛСР
        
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
        self.platform = "ЛСР"
        self.base_url = "https://zakupki.lsr.ru/tenders"
        # Список слов для поиска (как в старом коде)
        self.search_words = ['оценка', 'оценки', 'стоимости', 'оценочной']
    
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
        if not date_text:
            return None
        
        date_text = date_text.strip()
        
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
            card: BeautifulSoup элемент карточки (tr)
            
        Returns:
            Optional[Dict]: Данные тендера или None если не подходит по дате
        """
        try:
            tds = card.find_all("td")
            if len(tds) < 6:
                logger.warning("Недостаточно колонок в карточке")
                return None
            
            # Номер тендера (td[0])
            uniknumber = tds[0].get_text().strip()
            
            # Название (td[1])
            name = tds[1].get_text().strip()
            if not name:
                name = "Не указано"
            
            # Ссылка (td[2] > a)
            href = ""
            link_elem = tds[2].find("a")
            if link_elem:
                href_path = link_elem.get("href", "")
                if href_path:
                    if href_path.startswith("http"):
                        href = href_path
                    else:
                        href = "https://zakupki.lsr.ru/" + href_path.lstrip("/")
            
            # Дата начала приема заявок (td[3]) - для проверки диапазона
            date_from_text = tds[3].get_text().strip()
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
            
            # Дата окончания приема заявок (td[4]) - нужно убрать текст из i элемента
            date_to_text = tds[4].get_text().strip()
            # Убираем текст из i элемента если есть
            i_elem = tds[4].find("i")
            if i_elem:
                date_to_text = date_to_text.replace(i_elem.get_text(), "").strip()
            
            # Извлекаем дату из текста
            date_to_obj = self._parse_date(date_to_text)
            
            date_to = None
            date_to_display = "Не указана"
            if date_to_obj:
                date_to = date_to_obj.strftime("%d.%m.%Y")
                date_to_display = date_to_obj.strftime("%d.%m.%Y")
            
            # Заказчик (td[5])
            company = tds[5].get_text().strip()
            if not company:
                company = "Не указано"
            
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
    
    async def parse(self) -> List[Dict]:
        """
        Основной метод парсинга
        
        Returns:
            List[Dict]: Список найденных тендеров
        """
        logger.info("Запуск парсера ЛСР")
        
        page = await self.browser_manager.new_page()
        
        try:
            # Переход на страницу
            logger.info(f"Переход на страницу: {self.base_url}")
            await page.goto(self.base_url, wait_until='domcontentloaded', timeout=60000)
            
            # Ждем появления таблицы
            logger.info("Ожидание появления таблицы...")
            try:
                await page.wait_for_selector('tbody tr', timeout=30000)
                logger.info("✓ Таблица появилась в DOM")
            except Exception as e:
                logger.warning(f"⚠ Таблица не появилась: {e}")
            
            # Ждем немного для стабилизации
            await page.wait_for_timeout(2000)
            
            # Собираем тендеры по каждому поисковому слову
            all_tenders = []
            
            for search_word in self.search_words:
                logger.info(f"\nПоиск по слову: '{search_word}'")
                
                try:
                    # Находим поле поиска
                    search_input = page.locator("input[name='subject']")
                    if await search_input.count() == 0:
                        logger.warning(f"Поле поиска не найдено для слова '{search_word}'")
                        continue
                    
                    # Очищаем и вводим слово
                    await search_input.click()
                    await search_input.clear()
                    await search_input.fill(search_word)
                    await page.wait_for_timeout(1000)
                    
                    # Нажимаем кнопку поиска
                    submit_button = page.locator("button.btn.btn-submit.ml-auto")
                    if await submit_button.count() > 0:
                        await submit_button.click()
                        logger.info(f"✓ Выполнен поиск по слову '{search_word}'")
                    else:
                        logger.warning(f"Кнопка поиска не найдена для слова '{search_word}'")
                        continue
                    
                    # Ждем загрузки результатов
                    await page.wait_for_timeout(3000)
                    
                    # Получаем HTML
                    html_content = await page.content()
                    soup = BeautifulSoup(html_content, 'html.parser')
                    
                    # Находим таблицу
                    tbody = soup.find("tbody")
                    if not tbody:
                        logger.warning(f"Таблица не найдена для слова '{search_word}'")
                        continue
                    
                    # Находим все карточки
                    cards = tbody.find_all("tr")
                    logger.info(f"Найдено карточек для '{search_word}': {len(cards)}")
                    
                    # Парсим карточки
                    for i, card in enumerate(cards, 1):
                        logger.debug(f"Парсинг карточки {i}/{len(cards)} для '{search_word}'")
                        tender_data = self._parse_card(card)
                        if tender_data:
                            # Проверяем, нет ли дубликата по uniknumber
                            if not any(t.get('uniknumber') == tender_data['uniknumber'] for t in all_tenders):
                                all_tenders.append(tender_data)
                            else:
                                logger.debug(f"Тендер {tender_data['uniknumber']} уже добавлен, пропускаем")
                
                except Exception as e:
                    logger.error(f"Ошибка при поиске по слову '{search_word}': {e}")
                    continue
            
            logger.info(f"\n✓ Парсинг завершен. Всего найдено уникальных тендеров: {len(all_tenders)}")
            return all_tenders
            
        except Exception as e:
            logger.error(f"Ошибка при парсинге ЛСР: {e}", exc_info=True)
            return []
        finally:
            await page.close()
