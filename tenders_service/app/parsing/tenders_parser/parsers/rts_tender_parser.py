import logging
import asyncio
import random
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from bs4 import BeautifulSoup
from ..config import MIN_PRICE

logger = logging.getLogger(__name__)

class RtsTenderParser:
    """Парсер для площадки РТС Тендер (rts-tender.ru)"""
    
    def __init__(self, browser_manager, days_back: int = 1):
        """
        Инициализация парсера РТС Тендер
        
        Args:
            browser_manager: Менеджер браузера
            days_back: Количество дней для проверки (по умолчанию 1)
        """
        self.browser_manager = browser_manager
        self.days_back = days_back
        self.platform = "РТС Тендер"
        self.base_url = "https://www.rts-tender.ru/poisk"
        
    async def _select_date_in_datepicker(self, page, input_selector: str, date_obj: datetime):
        """
        Выбор даты в React Datepicker
        
        Args:
            page: Страница Playwright
            input_selector: Селектор инпута, по которому нужно кликнуть
            date_obj: Объект даты для выбора
        """
        try:
            # 1. Кликаем по инпуту
            input_el = await page.wait_for_selector(input_selector, timeout=5000)
            if not input_el:
                logger.error(f"Не найден инпут: {input_selector}")
                return

            await input_el.click()
            await asyncio.sleep(random.uniform(0.5, 1.0))
            
            # 2. Ждем появления datepicker (или его контейнера)
            try:
                datepicker = await page.wait_for_selector('.react-datepicker', timeout=5000)
                if not datepicker:
                    logger.error("Datepicker не появился")
                    return
            except Exception:
                logger.error("Datepicker не появился (timeout)")
                return

            # 3. Выбираем год
            target_year = str(date_obj.year)
            year_select = await page.wait_for_selector('select.react-datepicker__year-select', timeout=2000)
            if year_select:
                await year_select.select_option(value=target_year)
                await asyncio.sleep(random.uniform(0.2, 0.5))
            
            # 4. Выбираем месяц (0-11)
            target_month = str(date_obj.month - 1)
            month_select = await page.wait_for_selector('select.react-datepicker__month-select', timeout=2000)
            if month_select:
                await month_select.select_option(value=target_month)
                await asyncio.sleep(random.uniform(0.2, 0.5))
            
            # 5. Выбираем день
            # Класс дня: react-datepicker__day--0XX (3 цифры)
            day_str = f"{date_obj.day:03d}"
            day_class = f"react-datepicker__day--{day_str}"
            
            # Ищем элемент дня, который НЕ имеет класса outside-month
            day_selector = f'div.{day_class}:not(.react-datepicker__day--outside-month)'
            
            day_el = await page.wait_for_selector(day_selector, timeout=2000)
            if day_el:
                await day_el.click()
                await asyncio.sleep(random.uniform(0.5, 1.0))
            else:
                logger.error(f"Не найден день {date_obj.day} в datepicker")
                
        except Exception as e:
            logger.error(f"Ошибка при выборе даты в datepicker: {e}")

    def _parse_card(self, card) -> Optional[Dict]:
        """
        Парсинг карточки тендера
        
        Args:
            card: HTML элемент карточки
            
        Returns:
            Dict: Словарь с данными тендера или None
        """
        try:
            tender_data = {'platform': self.platform}
            
            # Номер закупки и ссылка
            # <a ... href="https://223.rts-tender.ru/supplier/auction/Trade/View.aspx?Id=3805653#1" ...>РТС-ТЕНДЕР</a>
            # Но лучше брать ссылку "ПОДРОБНЕЕ"
            # <a href="/poisk/id/l32615778759-1/" ...>ПОДРОБНЕЕ</a>
            
            # Номер закупки часто дублируется в разных местах
            # <a target="_blank" href="..." class="link">Закупка №32615778759 в ЕИС</a>
            
            # Ссылка
            more_link = card.select_one('a.button-red')
            if more_link:
                href = more_link.get('href')
                if href:
                    if href.startswith('/'):
                        tender_data['href'] = f"https://www.rts-tender.ru{href}"
                    else:
                        tender_data['href'] = href
                        
            # Номер закупки (uniknumber)
            # Из JSON в data-purchase-info или из ссылки
            # data-purchase-info="{&quot;PurchaseId&quot;:&quot;l32615778759-1&quot;,&quot;RegistrationNumber&quot;:&quot;32615778759&quot;...}"
            if more_link and more_link.has_attr('data-purchase-info'):
                try:
                    import json
                    info_str = more_link['data-purchase-info']
                    info = json.loads(info_str)
                    tender_data['uniknumber'] = info.get('RegistrationNumber') or info.get('PurchaseId')
                except Exception:
                    pass
            
            if not tender_data.get('uniknumber'):
                # Пробуем найти в тексте "Закупка №..."
                eis_link = card.select_one('div.card-item__about a.link')
                if eis_link:
                    text = eis_link.get_text(strip=True)
                    if 'Закупка №' in text:
                        tender_data['uniknumber'] = text.replace('Закупка №', '').replace('в ЕИС', '').strip()
            
            # Название закупки
            # <div class="card-item__title" data-annotation="PurchaseName">...</div>
            title_elem = card.select_one('div.card-item__title')
            if title_elem:
                tender_data['name'] = title_elem.get_text(strip=True)
                
            # Цена
            # <div class="card-item__properties-desc" itemprop="price" content="4064775.00">4 064 775,00 <span ...>₽</span></div>
            price_elem = card.select_one('div.card-item__properties-desc[itemprop="price"]')
            if price_elem:
                price_content = price_elem.get('content')
                if price_content:
                    try:
                        tender_data['sum'] = float(price_content)
                    except ValueError:
                        pass
                
                # Отображаемая цена
                tender_data['price_display'] = price_elem.get_text(strip=True)
                
            # Заказчик
            # <div class="card-item__organization-title">ЗАКАЗЧИК</div> ... <div class="card-item__organization-main"> <p> <span class="text--bold">...</span> </p>
            # Сложно найти однозначно, так как есть и Организатор
            
            # Ищем блок с заголовком ЗАКАЗЧИК
            org_blocks = card.select('div.card-item__organization')
            for block in org_blocks:
                title = block.select_one('div.card-item__organization-title')
                if title and 'ЗАКАЗЧИК' in title.get_text(strip=True):
                    # Ищем название
                    name_span = block.select_one('div.card-item__organization-main span.text--bold')
                    if name_span:
                        tender_data['company'] = name_span.get_text(strip=True)
                    break
            
            # Даты
            # <time itemprop="availabilityStarts" datetime="06.03.2026 17:13:53 +03:00"> <b>6 мар. 2026</b> 17:13 мск</time>
            # <time itemprop="availabilityEnds" datetime="13.03.2026 18:00:00 +03:00"> <b>13 мар. 2026</b> 18:00 мск</time>
            
            # Дата публикации
            pub_date_elem = card.select_one('time[itemprop="availabilityStarts"]')
            if pub_date_elem:
                # Берем текст для отображения
                tender_data['date_published_display'] = pub_date_elem.get_text(strip=True)
                
                # Берем datetime атрибут для ISO
                dt_str = pub_date_elem.get('datetime')
                if dt_str:
                    # 06.03.2026 17:13:53 +03:00
                    try:
                        # Упрощаем парсинг, отбрасывая часовой пояс если сложно
                        dt_part = dt_str.split('+')[0].strip()
                        dt = datetime.strptime(dt_part, "%d.%m.%Y %H:%M:%S")
                        tender_data['date_published'] = dt.isoformat()
                    except ValueError:
                        pass
                        
            # Дата окончания
            end_date_elem = card.select_one('time[itemprop="availabilityEnds"]')
            if end_date_elem:
                tender_data['date_to_display'] = end_date_elem.get_text(strip=True)
                
                dt_str = end_date_elem.get('datetime')
                if dt_str:
                    try:
                        dt_part = dt_str.split('+')[0].strip()
                        dt = datetime.strptime(dt_part, "%d.%m.%Y %H:%M:%S")
                        tender_data['date_to'] = dt.isoformat()
                    except ValueError:
                        pass
                        
            return tender_data
            
        except Exception as e:
            logger.error(f"Ошибка при парсинге карточки РТС Тендер: {e}")
            return None

    async def parse(self) -> List[Dict]:
        """
        Запуск парсинга
        
        Returns:
            List[Dict]: Список найденных тендеров
        """
        page = await self.browser_manager.new_page()
        
        try:
            logger.info(f"Загрузка страницы {self.base_url}")
            await page.goto(self.base_url, wait_until='domcontentloaded', timeout=60000)
            logger.info("Ожидание 10 секунд после загрузки (анти-бот)...")
            await asyncio.sleep(10 + random.uniform(2, 4))
            
            # 0. Вводим ключевое слово "оценка"
            # <input type="text" class="search__text" placeholder="Введите ключевое слово или номер извещения">
            logger.info("Ввод ключевого слова 'оценка'...")
            try:
                search_input = await page.wait_for_selector('input.search__text', timeout=10000)
                if search_input:
                    await search_input.click()
                    await search_input.fill("оценка")
                    await asyncio.sleep(random.uniform(0.5, 1.0))
            except Exception as e:
                logger.error(f"Не удалось ввести поисковый запрос: {e}")
            
            # 1. Открываем настройки поиска
            # <div class="main-search__settings"><b class="counter counter--wide">7</b><span class="main-search__settings-btn">Настройка поиска</span><i class="icon-settings-edit"></i></div>
            logger.info("Открытие настроек поиска...")
            try:
                settings_btn = await page.wait_for_selector('div.main-search__settings', timeout=10000)
                if settings_btn:
                    await settings_btn.click()
                    await asyncio.sleep(random.uniform(1, 2))
            except Exception as e:
                logger.error(f"Не удалось найти или кликнуть кнопку настроек: {e}")
                return []
                
            # 2. Скроллим вниз (как просил пользователь)
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            await asyncio.sleep(random.uniform(1, 2))
            
            # 3. Находим блок фильтров по датам и раскрываем его
            # <div class="modal-settings-section"><div class="filter-title"><div class="title-collapse title-collapse--more">Фильтры по датам...
            logger.info("Поиск фильтров по датам...")
            try:
                # Ищем заголовок секции с текстом "Фильтры по датам"
                # Используем xpath для точности поиска по тексту
                date_filter_section = await page.wait_for_selector('//div[contains(@class, "title-collapse") and contains(text(), "Фильтры по датам")]', timeout=10000)
                if date_filter_section:
                    # Проверяем, не раскрыт ли он уже (по классу title-collapse--more, возможно он меняется при клике)
                    # Но пользователь сказал "Находим эту штуку. Раскрываем её"
                    await date_filter_section.click()
                    await asyncio.sleep(random.uniform(1, 2))
            except Exception as e:
                logger.warning(f"Не удалось найти секцию фильтров по датам (возможно она уже открыта или селектор неверный): {e}")
            
            # 4. Заполняем даты публикации
            today = datetime.now()
            start_date = today - timedelta(days=self.days_back)
            
            logger.info(f"Установка диапазона дат публикации: {start_date.strftime('%d.%m.%Y')} - {today.strftime('%d.%m.%Y')}")
            
            # Селекторы инпутов (ОТ и ДО)
            # XPath для первого инпута (ОТ)
            input_from_selector = '//div[contains(@class, "grid-column-2")]/div[contains(@class, "form-group__title") and contains(text(), "ОПУБЛИКОВАНО")]/following-sibling::div//div[contains(@class, "form-group__cell")][1]//input'
            
            # XPath для второго инпута (ДО) - в последней ячейке
            input_to_selector = '//div[contains(@class, "grid-column-2")]/div[contains(@class, "form-group__title") and contains(text(), "ОПУБЛИКОВАНО")]/following-sibling::div//div[contains(@class, "form-group__cell")][last()]//input'
            
            try:
                # Выбор даты ОТ
                await self._select_date_in_datepicker(page, input_from_selector, start_date)
                
                # Выбор даты ДО
                await self._select_date_in_datepicker(page, input_to_selector, today)
                    
            except Exception as e:
                logger.error(f"Ошибка при заполнении дат: {e}")
            
            # 5. Установка минимальной цены
            # <div class="modal-settings-section"><div class="filter-title"><div class="title-collapse title-collapse--more">НМЦ - начальная максимальная цена</div>
            logger.info(f"Установка минимальной цены: {MIN_PRICE}")
            try:
                # Раскрываем блок НМЦ если нужно
                price_filter_section = await page.wait_for_selector('//div[contains(@class, "title-collapse") and contains(text(), "НМЦ")]', timeout=5000)
                if price_filter_section:
                    await price_filter_section.click()
                    await asyncio.sleep(random.uniform(1, 2))
                
                # Ищем поле ввода "От"
                # <input class="simple-text" placeholder="От" type="text" inputmode="numeric">
                # Находим относительно заголовка НМЦ
                price_input = await page.wait_for_selector('//div[contains(@class, "title-collapse") and contains(text(), "НМЦ")]/../following-sibling::div//input[@placeholder="От"]', timeout=5000)
                if price_input:
                    await price_input.click()
                    await price_input.type(str(MIN_PRICE), delay=100)
                    await page.keyboard.press('Enter')
                    await asyncio.sleep(random.uniform(0.5, 1.5))
            except Exception as e:
                logger.warning(f"Ошибка при установке цены (возможно блок скрыт или селектор неверный): {e}")

            # 6. Клик на кнопку "Найти"
            # <div class="main-search__controls bottomFilterSearch"><button class="search__btn bottomFilterSearch">Найти</button></div>
            logger.info("Запуск поиска (bottomFilterSearch)...")
            try:
                # Используем селектор для кнопки внутри блока с классом bottomFilterSearch
                search_btn = await page.wait_for_selector('button.search__btn.bottomFilterSearch', timeout=5000)
                if search_btn:
                    await search_btn.click()
            except Exception as e:
                logger.error(f"Не удалось найти кнопку поиска: {e}")
                return []
                
            # 7. Ожидание загрузки (5-15 сек)
            logger.info("Ожидание загрузки результатов (5-15 сек)...")
            wait_time = random.uniform(5, 15)
            await asyncio.sleep(wait_time)
            
            all_tenders = []
            page_num = 1
            
            while True:
                logger.info(f"Обработка страницы {page_num}...")
                
                # Ждем появления карточек
                try:
                    await page.wait_for_selector('div.card-item', timeout=10000)
                except Exception:
                    logger.warning(f"Карточки тендеров не появились на странице {page_num} (возможно ничего не найдено)")
                    if page_num == 1:
                        break
                
                # Парсинг карточек
                html_content = await page.content()
                soup = BeautifulSoup(html_content, 'html.parser')
                
                cards = soup.select('div.cards div.card-item')
                logger.info(f"Найдено карточек на странице {page_num}: {len(cards)}")
                
                if not cards:
                    logger.info("Карточек нет, завершаем парсинг.")
                    break
                
                for card in cards:
                    tender_data = self._parse_card(card)
                    if tender_data:
                        all_tenders.append(tender_data)
                
                # Пагинация
                try:
                    # Скроллим вниз страницы, чтобы пагинация стала видимой и активной
                    await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    await asyncio.sleep(random.uniform(1, 2))
                    
                    # Ищем кнопку "Следующая страница"
                    # <a href="?page=3" class="page-link next">&gt;</a>
                    # Используем селектор для ссылки с классом next внутри пагинации
                    next_btn_selector = 'div.pagination a.page-link.next'
                    next_btn = await page.query_selector(next_btn_selector)
                    
                    if next_btn:
                        logger.info(f"Переход на следующую страницу...")
                        # Используем page.click вместо next_btn.click(), так как элемент может обновиться в DOM
                        await page.click(next_btn_selector)
                        page_num += 1
                        
                        # Ожидание загрузки (как просил пользователь: до загрузки + 1-3 сек)
                        try:
                            await page.wait_for_load_state('domcontentloaded', timeout=15000)
                        except Exception:
                            pass
                            
                        # Дополнительная задержка 1-3 сек
                        await asyncio.sleep(random.uniform(1, 3))
                    else:
                        logger.info("Следующая страница не найдена (конец списка), завершаем парсинг.")
                        break
                        
                except Exception as e:
                    logger.error(f"Ошибка при пагинации: {e}")
                    break
                    
            return all_tenders
            
        except Exception as e:
            logger.error(f"Ошибка при работе с РТС Тендер: {e}")
            return []
        finally:
            await page.close()
