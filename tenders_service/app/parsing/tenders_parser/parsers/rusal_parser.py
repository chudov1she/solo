"""
Парсер для площадки РУСАЛ
"""
import re
import logging
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from bs4 import BeautifulSoup
from playwright.async_api import Page

from ..utils.date_utils import MONTHS

logger = logging.getLogger(__name__)


class RusalParser:
    """Парсер для площадки РУСАЛ"""
    
    def __init__(self, browser_manager, black_list: List[str] = None, white_list: List[str] = None, days_back: int = 1):
        """
        Инициализация парсера РУСАЛ
        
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
        self.platform = "РУСАЛ"
        self.base_url = "https://rusal.ru/suppliers/selection/search/?q=&selection%5B%5D=current&section=ALL&region%5B%5D=ALL&region%5B%5D=50948&region%5B%5D=50924&region%5B%5D=50920&region%5B%5D=50917&region%5B%5D=50919&region%5B%5D=50952&region%5B%5D=50943&region%5B%5D=50947&region%5B%5D=50937&region%5B%5D=50938&region%5B%5D=165125&region%5B%5D=50934&region%5B%5D=50936&region%5B%5D=50944&region%5B%5D=50921&region%5B%5D=165996&region%5B%5D=50916&region%5B%5D=50922&region%5B%5D=173151&region%5B%5D=50929&region%5B%5D=50931&region%5B%5D=50942&region%5B%5D=111342&region%5B%5D=50918&region%5B%5D=111889&region%5B%5D=50950&region%5B%5D=50923&region%5B%5D=50927&region%5B%5D=50925&region%5B%5D=50932&region%5B%5D=166556&region%5B%5D=51296&region%5B%5D=50928&region%5B%5D=50946&region%5B%5D=50945&region%5B%5D=136081&region%5B%5D=163877&region%5B%5D=50951&region%5B%5D=148303&region%5B%5D=134444&region%5B%5D=50926&region%5B%5D=50930&region%5B%5D=50933&region%5B%5D=50940&region%5B%5D=50935&region%5B%5D=164849&region%5B%5D=141711&region%5B%5D=50939&region%5B%5D=111686&region%5B%5D=50941&region%5B%5D=50915&region%5B%5D=50949&client%5B%5D=ALL&client%5B%5D=50968&client%5B%5D=50959&client%5B%5D=50967&client%5B%5D=50972&client%5B%5D=50965&client%5B%5D=50980&client%5B%5D=50981&client%5B%5D=50986&client%5B%5D=50996&client%5B%5D=50997&client%5B%5D=165997&client%5B%5D=106661&client%5B%5D=50987&client%5B%5D=50991&client%5B%5D=134445&client%5B%5D=77338&client%5B%5D=50969&client%5B%5D=50995&client%5B%5D=51001&client%5B%5D=111343&client%5B%5D=50955&client%5B%5D=50957&client%5B%5D=51002&client%5B%5D=50974&client%5B%5D=50999&client%5B%5D=50979&client%5B%5D=50982&client%5B%5D=50984&client%5B%5D=50985&client%5B%5D=51003&client%5B%5D=111685&client%5B%5D=50976&client%5B%5D=50975&client%5B%5D=54174&client%5B%5D=50954&client%5B%5D=50970&client%5B%5D=50992&client%5B%5D=50956&client%5B%5D=50964&client%5B%5D=50961&client%5B%5D=50966&client%5B%5D=165124&client%5B%5D=50978&client%5B%5D=51000&client%5B%5D=51004&client%5B%5D=94520&client%5B%5D=166557&client%5B%5D=56088&client%5B%5D=51459&client%5B%5D=55917&client%5B%5D=70759&client%5B%5D=56992&client%5B%5D=141713&client%5B%5D=148302&client%5B%5D=130023&client%5B%5D=107874&client%5B%5D=111367&client%5B%5D=94450&client%5B%5D=150866&client%5B%5D=111890&client%5B%5D=50962&client%5B%5D=125706&client%5B%5D=50989&client%5B%5D=61931&client%5B%5D=51534&client%5B%5D=178530&client%5B%5D=164848&client%5B%5D=141420&client%5B%5D=134257&client%5B%5D=141712&client%5B%5D=136082&client%5B%5D=51549&client%5B%5D=132456&client%5B%5D=141307&client%5B%5D=51005&client%5B%5D=193850&client%5B%5D=51006&client%5B%5D=163617&client%5B%5D=50988&client%5B%5D=50963&client%5B%5D=51201&client%5B%5D=53184&client%5B%5D=94521&client%5B%5D=93536&client%5B%5D=51007&client%5B%5D=53239&client%5B%5D=92708&client%5B%5D=94283&client%5B%5D=111687&client%5B%5D=68021&client%5B%5D=50994&client%5B%5D=111688&client%5B%5D=135899&client%5B%5D=148300&client%5B%5D=51008&client%5B%5D=148301&client%5B%5D=168833&client%5B%5D=94818&client%5B%5D=61940&client%5B%5D=51297&client%5B%5D=94519&client%5B%5D=50958&client%5B%5D=50971&client%5B%5D=50998&client%5B%5D=50977&client%5B%5D=51010&client%5B%5D=51009&client%5B%5D=50983&apply_filter=Y"
    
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
            date_text: Текст даты
            
        Returns:
            Optional[datetime]: Объект datetime или None
        """
        if not date_text:
            return None
        
        date_text = date_text.strip()
        
        # Пробуем различные форматы дат
        # Формат "DD.MM.YYYY"
        date_match = re.search(r'(\d{2})\.(\d{2})\.(\d{4})', date_text)
        if date_match:
            try:
                day, month, year = date_match.groups()
                return datetime(int(year), int(month), int(day))
            except:
                pass
        
        # Формат "DD MM YYYY" или "DD месяца YYYY"
        # TODO: Добавить парсинг других форматов при необходимости
        
        return None
    
    def _get_page_url(self, page_num: int) -> str:
        """
        Формирование URL для страницы
        
        Args:
            page_num: Номер страницы (1, 2, 3, ...)
            
        Returns:
            str: URL с правильным параметром PAGEN_1
        """
        if page_num == 1:
            # Первая страница - без параметра PAGEN_1
            return self.base_url
        else:
            # Вторая страница = PAGEN_1=2, третья = PAGEN_1=3, и т.д.
            return f"{self.base_url}&PAGEN_1={page_num}"
    
    def _get_date_from_from_detail(self, detail_block) -> Optional[datetime]:
        """
        Извлечение даты размещения (публикации) из блока деталей
        
        Args:
            detail_block: BeautifulSoup элемент блока деталей
            
        Returns:
            Optional[datetime]: Дата размещения или None
        """
        try:
            rows = detail_block.find_all("div", {"class": "sel-detail__row"})
            for row in rows:
                left_elem = row.find("div", {"class": "sel-detail__left"})
                right_elem = row.find("div", {"class": "sel-detail__right"})
                
                if not left_elem or not right_elem:
                    continue
                
                label = left_elem.get_text().strip()
                value = right_elem.get_text().strip()
                
                # Дата размещения (публикации)
                if "Дата размещения" in label:
                    return self._parse_date(value)
        except Exception as e:
            logger.debug(f"Ошибка извлечения даты размещения из деталей: {e}")
        return None
    
    def _parse_card(self, card) -> Optional[Dict]:
        """
        Парсинг одной карточки тендера (базовые данные со списка)
        
        Args:
            card: BeautifulSoup элемент карточки (tr с классом js-pagination-item)
            
        Returns:
            Optional[Dict]: Базовые данные тендера или None
        """
        try:
            tds = card.find_all("td")
            if len(tds) < 5:
                logger.warning("Недостаточно колонок в карточке")
                return None
            
            # Ссылка (атрибут data-href-blank) - нужна для перехода на детальную страницу
            href = ""
            if "data-href-blank" in card.attrs:
                href_path = card["data-href-blank"]
                if href_path.startswith("http"):
                    href = href_path
                else:
                    href = "https://rusal.ru/" + href_path.lstrip("/")
            
            if not href:
                logger.warning("Не найдена ссылка на карточку")
                return None
            
            # Базовые данные (будут дополнены при парсинге детальной страницы)
            tender_data = {
                'platform': self.platform,
                'href': href,
                'sum': None,
                'price_display': "Не указана"
            }
            
            return tender_data
            
        except Exception as e:
            logger.error(f"Ошибка парсинга карточки: {e}")
            return None
    
    async def _parse_detail_page(self, page: Page, href: str) -> Optional[Dict]:
        """
        Парсинг детальной страницы тендера
        
        Args:
            page: Страница браузера
            href: Ссылка на детальную страницу
            
        Returns:
            Optional[Dict]: Полные данные тендера или None
        """
        try:
            logger.debug(f"Переход на детальную страницу: {href}")
            
            # Переходим на детальную страницу
            await page.goto(href, wait_until='domcontentloaded', timeout=60000)
            
            # Ждем появления блока с деталями
            try:
                await page.wait_for_selector('div.sel-detail', timeout=30000)
                logger.debug("✓ Блок деталей появился")
            except Exception as e:
                logger.warning(f"⚠ Блок деталей не появился: {e}")
            
            # Ждем немного для стабилизации
            await page.wait_for_timeout(1000)
            
            # Получаем HTML
            html_content = await page.content()
            soup = BeautifulSoup(html_content, 'html.parser')
            
            detail_block = soup.find("div", {"class": "sel-detail"})
            if not detail_block:
                logger.warning("Не найден блок деталей на странице")
                return None
            
            # Инициализируем данные
            tender_data = {
                'platform': self.platform,
                'href': href,
                'sum': None,
                'price_display': "Не указана"
            }
            
            # Парсим все строки из таблицы
            rows = detail_block.find_all("div", {"class": "sel-detail__row"})
            
            for row in rows:
                left_elem = row.find("div", {"class": "sel-detail__left"})
                right_elem = row.find("div", {"class": "sel-detail__right"})
                
                if not left_elem or not right_elem:
                    continue
                
                label = left_elem.get_text().strip()
                value = right_elem.get_text().strip()
                
                # № лота
                if "№ лота" in label or "№" in label:
                    tender_data['uniknumber'] = value
                
                # Дата размещения (публикация)
                elif "Дата размещения" in label:
                    date_from_obj = self._parse_date(value)
                    if date_from_obj:
                        # Проверяем, входит ли дата публикации в диапазон days_back (только нижняя граница)
                        # Будущие даты тоже учитываются
                        today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
                        date_from_limit = today - timedelta(days=self.days_back)
                        
                        # Если дата публикации раньше нижней границы, возвращаем None
                        if date_from_obj.date() < date_from_limit.date():
                            logger.debug(f"Тендер пропущен: дата публикации {date_from_obj.date()} раньше {date_from_limit.date()}")
                            return None
                
                # Срок окончания приёма заявки
                elif "Срок окончания" in label or "окончания приёма" in label:
                    date_to_obj = self._parse_date(value)
                    if date_to_obj:
                        tender_data['date_to'] = date_to_obj.strftime("%d.%m.%Y")
                        tender_data['date_to_display'] = date_to_obj.strftime("%d.%m.%Y")
                    else:
                        tender_data['date_to'] = None
                        tender_data['date_to_display'] = "Не указана"
                
                # Описание лота (название)
                elif "Описание лота" in label:
                    name = value.strip()
                    # Убираем "(id...)" из названия если есть
                    name = re.sub(r'\s*\(id\d+\)', '', name).strip()
                    tender_data['name'] = name if name else "Не указано"
                
                # Заказчик
                elif "Заказчик" in label:
                    # Берем часть до "—" если есть
                    company = value.split("—")[0].strip() if "—" in value else value.strip()
                    tender_data['company'] = company if company else "Не указано"
            
            # Проверяем, что все обязательные поля заполнены
            if not tender_data.get('name'):
                tender_data['name'] = "Не указано"
            if not tender_data.get('company'):
                tender_data['company'] = "Не указано"
            if 'date_to' not in tender_data:
                tender_data['date_to'] = None
                tender_data['date_to_display'] = "Не указана"
            if 'uniknumber' not in tender_data:
                tender_data['uniknumber'] = ""
            
            return tender_data
            
        except Exception as e:
            logger.error(f"Ошибка парсинга детальной страницы {href}: {e}")
            return None
    
    async def parse(self) -> List[Dict]:
        """
        Основной метод парсинга
        
        Returns:
            List[Dict]: Список найденных тендеров
        """
        logger.info("Запуск парсера РУСАЛ")
        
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
                
                # Ждем появления таблицы с карточками
                logger.info("Ожидание появления карточек...")
                try:
                    await page.wait_for_selector('tr.js-pagination-item', timeout=30000)
                    logger.info("✓ Карточки появились в DOM")
                except Exception as e:
                    logger.warning(f"⚠ Карточки не появились: {e}")
                    # Если карточки не появились, возможно, страница пустая - прекращаем парсинг
                    break
                
                # Ждем немного для стабилизации
                await page.wait_for_timeout(2000)
                
                # Получаем HTML
                html_content = await page.content()
                soup = BeautifulSoup(html_content, 'html.parser')
                
                # Находим все карточки
                cards = soup.find_all("tr", {"class": "js-pagination-item"})
                logger.info(f"Найдено карточек на странице {page_num}: {len(cards)}")
                
                if not cards:
                    logger.info(f"На странице {page_num} нет карточек. Прекращаем парсинг.")
                    break
                
                # Парсим карточки - сначала получаем ссылки
                card_links = []
                for i, card in enumerate(cards, 1):
                    logger.debug(f"Обработка карточки {i}/{len(cards)} на странице {page_num}")
                    base_data = self._parse_card(card)
                    if base_data and base_data.get('href'):
                        card_links.append(base_data['href'])
                
                logger.info(f"Найдено ссылок на карточки на странице {page_num}: {len(card_links)}")
                
                # Теперь переходим на каждую детальную страницу и парсим данные
                # Проверяем дату размещения (публикации) для каждой карточки по порядку
                page_tenders = []
                for i, href in enumerate(card_links, 1):
                    logger.info(f"Парсинг детальной страницы {i}/{len(card_links)} на странице {page_num}")
                    
                    # Переходим на детальную страницу для проверки даты размещения
                    try:
                        await page.goto(href, wait_until='domcontentloaded', timeout=60000)
                        
                        # Ждем появления блока с деталями
                        try:
                            await page.wait_for_selector('div.sel-detail', timeout=30000)
                        except Exception as e:
                            logger.warning(f"⚠ Блок деталей не появился: {e}")
                        
                        await page.wait_for_timeout(1000)
                        
                        # Получаем HTML для проверки даты размещения
                        detail_html = await page.content()
                        detail_soup = BeautifulSoup(detail_html, 'html.parser')
                        detail_block = detail_soup.find("div", {"class": "sel-detail"})
                        
                        if detail_block:
                            # Проверяем дату размещения (публикации) перед полным парсингом
                            date_from_obj = self._get_date_from_from_detail(detail_block)
                            if date_from_obj:
                                date_from_only = date_from_obj.date()
                                logger.debug(f"Дата размещения карточки {i} на странице {page_num}: {date_from_only}")
                                
                                # Прекращаем парсинг, когда дата размещения раньше нижней границы (вчера при days_back=1)
                                if date_from_only < date_from_limit:
                                    logger.info(f"Дата размещения карточки {i} ({date_from_only}) раньше границы ({date_from_limit}). Прекращаем парсинг.")
                                    should_continue = False
                                    break  # Прекращаем обработку карточек на этой странице
                        
                        # Парсим полные данные тендера
                        tender_data = await self._parse_detail_page(page, href)
                        if tender_data:
                            all_tenders.append(tender_data)
                            page_tenders.append(tender_data)
                        else:
                            logger.debug(f"Тендер {i} не прошел фильтрацию или не удалось распарсить")
                    except Exception as e:
                        logger.error(f"Ошибка при обработке карточки {i}: {e}")
                        continue
                
                logger.info(f"✓ Страница {page_num}: обработано {len(page_tenders)} тендеров")
                
                # Если не должны продолжать (дата окончания меньше текущей), выходим
                if not should_continue:
                    break
                
                # Переходим к следующей странице
                page_num += 1
                
                # Защита от бесконечного цикла (максимум 100 страниц)
                if page_num > 100:
                    logger.warning("Достигнут лимит страниц (100). Прекращаем парсинг.")
                    break
                
                # Небольшая пауза между страницами
                await page.wait_for_timeout(2000)
            
            logger.info(f"\n{'='*50}")
            logger.info(f"✓ Парсинг завершен. Всего обработано страниц: {page_num - 1}")
            logger.info(f"✓ Всего найдено тендеров: {len(all_tenders)}")
            logger.info(f"{'='*50}")
            return all_tenders
            
        except Exception as e:
            logger.error(f"Ошибка при парсинге РУСАЛ: {e}", exc_info=True)
            return []
        finally:
            await page.close()
