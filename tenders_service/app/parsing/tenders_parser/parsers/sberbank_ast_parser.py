import logging
import asyncio
import random
import re
from typing import List, Dict, Optional
from urllib.parse import urlparse
from datetime import datetime, timedelta
from bs4 import BeautifulSoup
from ..config import MIN_PRICE

logger = logging.getLogger(__name__)

class SberbankAstParser:
    """Парсер для площадки Сбербанк АСТ"""
    
    def __init__(self, browser_manager, black_list: List[str] = None, white_list: List[str] = None, days_back: int = 1):
        """
        Инициализация парсера Сбербанк АСТ
        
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
        self.platform = "Сбербанк АСТ"
        # Актуальный листинг UTP; старый URL — fallback, если поддомен utp недоступен или отдаёт ошибку.
        self.base_url = "https://utp.sberbank-ast.ru/Main/List/UnitedPurchaseListNew"
        self.legacy_url = "https://www.sberbank-ast.ru/UnitedPurchaseList.aspx"
        self._href_resolve_base = "https://utp.sberbank-ast.ru"

    def _absolute_href(self, href_val: str) -> str:
        v = (href_val or "").strip()
        if not v:
            return v
        if v.startswith("http://") or v.startswith("https://"):
            return v
        base = (getattr(self, "_href_resolve_base", None) or "https://utp.sberbank-ast.ru").rstrip("/")
        return f"{base}{v}" if v.startswith("/") else f"{base}/{v}"

    def _listing_urls_to_try(self) -> list[str]:
        """Порядок открытия: новый листинг, затем legacy (разные хосты — иногда доступен только один)."""
        out: list[str] = []
        for u in (self.base_url, self.legacy_url):
            s = (u or "").strip()
            if s and s not in out:
                out.append(s)
        return out

    def _parse_row(self, div) -> Optional[Dict]:
        """
        Парсинг одного блока тендера (div.purch-reestr-tbl-div)
        
        Args:
            div: BeautifulSoup элемент div
            
        Returns:
            Dict: Данные тендера или None
        """
        try:
            tender_data = {}
            tender_data['platform'] = self.platform
            
            # Основная строка с данными
            main_row = div.find('tr', attrs={'content': 'node:_source'})
            if not main_row:
                return None
                
            # --- Ссылка и номер ---
            # Номер: span.es-el-code-term
            code_span = main_row.find('span', class_='es-el-code-term')
            if code_span:
                tender_data['uniknumber'] = code_span.get_text().strip()
            
            # Ссылка: input[content="leaf:objectHrefTerm"]
            href_input = main_row.find('input', attrs={'content': 'leaf:objectHrefTerm'})
            if href_input and href_input.get('value'):
                href_val = href_input.get('value')
                if href_val and href_val.startswith("http"):
                    tender_data['href'] = href_val
                elif href_val:
                    tender_data["href"] = self._absolute_href(href_val)
            else:
                # Fallback для новой вёрстки: ищем первую осмысленную ссылку закупки.
                href_link = main_row.find("a", href=True)
                if href_link:
                    href_val = href_link.get("href")
                    if href_val and href_val.startswith("http"):
                        tender_data["href"] = href_val
                    elif href_val:
                        tender_data["href"] = self._absolute_href(href_val)
                
            if not tender_data.get('href'):
                return None
                
            # --- Название ---
            # span.es-el-name
            name_span = main_row.find('span', class_='es-el-name')
            if name_span:
                tender_data['name'] = name_span.get_text().strip()
            else:
                # Fallback для новой вёрстки.
                name_link = main_row.find("a", href=True)
                tender_data['name'] = name_link.get_text().strip() if name_link else "Без названия"
                
            # --- Компания (Заказчик) ---
            # div.es-el-org-name
            org_div = main_row.find('div', class_='es-el-org-name')
            if org_div:
                tender_data['company'] = org_div.get_text().strip()
            else:
                org_hint = main_row.find(string=re.compile(r"Заказчик", re.IGNORECASE))
                if org_hint and org_hint.parent:
                    sib = org_hint.parent.find_next("span")
                    tender_data['company'] = sib.get_text().strip() if sib else "Не указан"
                else:
                    tender_data['company'] = "Не указан"
                
            # --- Цена ---
            # span.es-el-amount
            price_span = main_row.find('span', class_='es-el-amount')
            if price_span:
                price_text = price_span.get_text().strip()
                tender_data['price_display'] = price_text
                try:
                    # Удаляем пробелы и преобразуем во float
                    clean_price = price_text.replace(' ', '').replace('\xa0', '')
                    tender_data['sum'] = float(clean_price)
                except:
                    tender_data['sum'] = None
            else:
                tender_data['sum'] = None
                tender_data['price_display'] = "Не указана"
                
            # Валюта
            currency_span = main_row.find('span', class_='es-el-currency')
            if currency_span:
                tender_data['price_display'] += f" {currency_span.get_text().strip()}"

            # --- Даты ---
            # Дата публикации: span[content="leaf:PublicDate"]
            public_date_span = main_row.find('span', attrs={'content': 'leaf:PublicDate'})
            if public_date_span:
                date_str = public_date_span.get_text().strip()
                # Обычно формат "05.03.2026 21:55"
                tender_data['date_published_display'] = date_str
                try:
                    # Берем только дату без времени
                    date_part = date_str.split(' ')[0]
                    dt = datetime.strptime(date_part, "%d.%m.%Y")
                    tender_data['date_published'] = dt.strftime("%Y-%m-%d")
                except:
                    pass
            
            # Дата окончания подачи заявок: span[content="leaf:RequestDate"]
            request_date_span = main_row.find('span', attrs={'content': 'leaf:RequestDate'})
            if request_date_span:
                date_str = request_date_span.get_text().strip()
                tender_data['date_to_display'] = date_str
                try:
                    date_part = date_str.split(' ')[0]
                    dt = datetime.strptime(date_part, "%d.%m.%Y")
                    tender_data['date_to'] = dt.strftime("%Y-%m-%d")
                except:
                    pass
            
            return tender_data
            
        except Exception as e:
            logger.error(f"Ошибка при парсинге блока Сбербанк АСТ: {e}")
            return None

    def _parse_generic_rows(self, soup: BeautifulSoup) -> list[Dict]:
        """Fallback для новой верстки, когда legacy-блоки .purch-reestr-tbl-div недоступны."""
        out: list[Dict] = []
        seen_hrefs: set[str] = set()
        links = soup.find_all("a", href=True)
        for link in links:
            href = str(link.get("href") or "").strip()
            if not href:
                continue
            href_low = href.lower()
            if "purchase" not in href_low and "trade" not in href_low and "objectcard" not in href_low:
                continue
            full_href = href if href.startswith("http") else self._absolute_href(href)
            if full_href in seen_hrefs:
                continue
            title = link.get_text().strip()
            if not title or len(title) < 6:
                continue
            container = link.find_parent("tr") or link.find_parent("div") or link.parent
            row_text = " ".join(container.get_text(" ", strip=True).split()) if container else title
            number_match = re.search(r"(?:№\s*|N\s*)([\w\-./]+)", row_text)
            out.append(
                {
                    "platform": self.platform,
                    "href": full_href,
                    "name": title,
                    "uniknumber": number_match.group(1) if number_match else "",
                    "company": "Не указан",
                    "sum": None,
                    "price_display": "Не указана",
                    "date_to_display": "",
                }
            )
            seen_hrefs.add(full_href)
        return out

    async def parse(self) -> List[Dict]:
        """
        Основной метод парсинга
        
        Returns:
            List[Dict]: Список найденных тендеров
        """
        logger.info("Запуск парсера Сбербанк АСТ (режим перебора всех тендеров)")
        
        page = await self.browser_manager.new_page()
        
        try:
            nav_ok = False
            last_nav_error: Exception | None = None
            for listing_url in self._listing_urls_to_try():
                try:
                    logger.info("Переход на страницу: %s", listing_url)
                    await page.goto(listing_url, wait_until="domcontentloaded", timeout=60000)
                    loc = urlparse(page.url)
                    self._href_resolve_base = f"{loc.scheme}://{loc.netloc}".rstrip("/")
                    nav_ok = True
                    break
                except Exception as e:
                    last_nav_error = e
                    logger.warning("Сбербанк АСТ: не удалось открыть %s — %s", listing_url, e)
            if not nav_ok:
                logger.error(
                    "Сбербанк АСТ: ни один URL листинга не открылся. "
                    "Частая причина — недоступность хоста из вашей сети (геоблок, корпоративный фаервол, "
                    "фильтрация IP датацентра). Нужен выход в интернет с доступом к sberbank-ast.ru "
                    "(например VPN/прокси в РФ). Последняя ошибка: %s",
                    last_nav_error,
                )
                return []
            await asyncio.sleep(random.uniform(2, 4))  # Задержка после загрузки
            
            # Ждем появления поисковой строки
            logger.info("Ожидание элементов поиска...")
            has_search = True
            try:
                await page.wait_for_selector('#searchInput', timeout=15000)
                await asyncio.sleep(random.uniform(1, 2))
            except Exception:
                # В новой версии страницы может быть иная панель фильтров.
                has_search = False
                logger.info("Поле #searchInput не найдено, продолжаем без UI-фильтров страницы")
            
            # Открываем фильтры
            if has_search:
                logger.info("Открытие фильтров...")
                # Кнопка "Добавить/изменить"
                await page.click('button.simple-button.orange-background')
                await asyncio.sleep(random.uniform(2, 3)) # Ждем анимации открытия
                
                # Ждем появления полей дат
                await page.wait_for_selector('#PublicDateMin', timeout=10000)
            
            # Вычисляем даты
            today = datetime.now()
            start_date = today - timedelta(days=self.days_back)
            
            # Формат даты для Сбербанк АСТ: DD.MM.YYYY HH:MM (16 символов)
            # Если ввести без времени, появляется ошибка валидации
            date_from_str = start_date.strftime("%d.%m.%Y 00:00")
            date_to_str = today.strftime("%d.%m.%Y 23:59")
            
            logger.info(f"Установка фильтра по дате публикации: {date_from_str} - {date_to_str}")
            
            # Заполняем даты
            # Используем type для имитации ввода пользователя, так как там маска
            if has_search:
                await page.click('#PublicDateMin')
                await page.fill('#PublicDateMin', date_from_str)
                await page.press('#PublicDateMin', 'Tab') # Переход на следующее поле
                await asyncio.sleep(random.uniform(0.5, 1.5))
                
                await page.click('#PublicDateMax')
                await page.fill('#PublicDateMax', date_to_str)
                await page.press('#PublicDateMax', 'Tab') # Уход с поля для валидации
                await asyncio.sleep(random.uniform(1, 2))
            
            # Заполняем минимальную цену, если она больше 0
            if has_search and MIN_PRICE > 0:
                logger.info(f"Установка фильтра по минимальной цене: {MIN_PRICE}")
                # Ищем поле ввода минимальной цены
                price_input_selector = 'tr[esfiltername="Начальная цена"] input[content="leaf:minvalue"]'
                try:
                    await page.wait_for_selector(price_input_selector, timeout=5000)
                    await page.click(price_input_selector)
                    await page.fill(price_input_selector, str(MIN_PRICE))
                    await page.press(price_input_selector, 'Tab')
                    await asyncio.sleep(random.uniform(0.5, 1.5))
                except Exception as e:
                    logger.warning(f"Не удалось установить фильтр цены: {e}")
            
            # Нажимаем поиск (кнопка "Поиск >")
            if has_search:
                logger.info("Запуск поиска...")
                # Ждем пока кнопка станет доступной (если была заблокирована валидацией)
                await page.wait_for_selector('button.mainSearchBar-find', state='visible')
                await page.click('button.mainSearchBar-find')
            
            # Ждем результатов
            # Либо таблица с результатами, либо сообщение, что ничего не найдено
            # У Сбербанка таблица результатов обычно подгружается динамически
            logger.info("Ожидание результатов...")
            
            # Дополнительная пауза перед проверкой результатов, так как поиск ajax
            await asyncio.sleep(random.uniform(3, 5))
            
            legacy_layout = True
            try:
                # Ждем либо результатов, либо (возможно) индикатора отсутствия
                # .purch-reestr-tbl-div - класс блока с тендером
                # Но если ничего не найдено, может быть другой элемент.
                # Пока ждем появление хотя бы одного блока или таймаут
                await page.wait_for_selector('.purch-reestr-tbl-div', timeout=20000)
                logger.info("Результаты найдены")
                await asyncio.sleep(random.uniform(1, 3)) # Пауза перед парсингом
                
                # Устанавливаем отображение по 100 элементов
                try:
                    logger.info("Проверка настройки отображения количества элементов...")
                    page_size_select = '#headerPagerSelect'
                    
                    # Проверяем наличие селектора
                    if await page.query_selector(page_size_select):
                        current_value = await page.evaluate(f"document.querySelector('{page_size_select}').value")
                        
                        if current_value != "100":
                            logger.info("Установка отображения по 100 элементов...")
                            await page.select_option(page_size_select, "100")
                            
                            # Ждем обновления таблицы
                            logger.info("Ожидание обновления таблицы после смены размера страницы...")
                            await asyncio.sleep(random.uniform(3, 5))
                            
                            # Ждем исчезновения индикатора загрузки или обновления контента
                            # Можно попробовать дождаться исчезновения старых элементов, но проще подождать загрузки новых
                            await page.wait_for_selector('.purch-reestr-tbl-div', timeout=20000)
                    else:
                        logger.info("Переключатель размера страницы не найден (возможно, мало результатов)")
                        
                except Exception as e:
                    logger.warning(f"Не удалось изменить количество элементов на странице: {e}")
                    
            except Exception as e:
                legacy_layout = False
                logger.warning(f"Legacy-результаты не найдены: {e}. Пробуем fallback новой верстки.")
            
            all_tenders = []
            page_num = 1
            stop_parsing = False
            
            # Сбрасываем время у start_date на начало дня для сравнения
            start_date = start_date.replace(hour=0, minute=0, second=0, microsecond=0)
            
            logger.info(f"Будем парсить тендеры с датой публикации >= {start_date.strftime('%Y-%m-%d')}")

            while not stop_parsing:
                logger.info(f"Обработка страницы {page_num}...")
                
                # Парсим контент текущей страницы
                html_content = await page.content()
                soup = BeautifulSoup(html_content, 'html.parser')
                
                # Блоки тендеров
                tender_divs = soup.find_all('div', class_='purch-reestr-tbl-div') if legacy_layout else []
                if legacy_layout:
                    logger.info(f"На странице {page_num} найдено элементов legacy: {len(tender_divs)}")
                    if not tender_divs:
                        logger.info("Тендеры в legacy-верстке не найдены, завершаем.")
                        break
                else:
                    generic_items = self._parse_generic_rows(soup)
                    logger.info(f"На странице {page_num} fallback-элементов: {len(generic_items)}")
                    if not generic_items:
                        break
                    all_tenders.extend(generic_items)
                    # Для fallback пока без надежной пагинации: лучше вернуть 1-ю страницу, чем 0 результатов.
                    break
                
                page_tenders_count = 0
                for div in tender_divs:
                    tender_data = self._parse_row(div)
                    if tender_data:
                        # Проверяем дату публикации для остановки парсинга
                        pub_date_str = tender_data.get('date_published_display') # "05.03.2026 21:55"
                        
                        if pub_date_str:
                            try:
                                # Пробуем спарсить с временем
                                if len(pub_date_str) > 10:
                                     pub_dt = datetime.strptime(pub_date_str, "%d.%m.%Y %H:%M")
                                else:
                                     pub_dt = datetime.strptime(pub_date_str, "%d.%m.%Y")
                                
                                # Если дата публикации меньше даты начала, то это старый тендер
                                if pub_dt < start_date:
                                    logger.info(f"Встречен старый тендер от {pub_date_str}. Останавливаем парсинг.")
                                    stop_parsing = True
                                    break # Прерываем цикл по тендерам
                                
                                # Дополнительно фильтруем по MIN_PRICE локально
                                if MIN_PRICE > 0:
                                    price = tender_data.get('sum')
                                    if price is not None and price < MIN_PRICE:
                                        continue 

                                all_tenders.append(tender_data)
                                page_tenders_count += 1
                                
                            except Exception as e:
                                logger.warning(f"Ошибка при проверке даты {pub_date_str}: {e}")
                                all_tenders.append(tender_data)
                                page_tenders_count += 1
                        else:
                            all_tenders.append(tender_data)
                            page_tenders_count += 1
                
                logger.info(f"Добавлено {page_tenders_count} тендеров со страницы {page_num}")
                
                if stop_parsing:
                    break
                
                # Переход на следующую страницу
                try:
                    next_page_num = page_num + 1
                    # Ищем кнопку с номером следующей страницы внутри #footerPager
                    # Селектор: span с атрибутом content="next_page_num"
                    next_page_selector = f"#footerPager span[content='{next_page_num}']"
                    
                    if await page.locator(next_page_selector).count() > 0:
                         logger.info(f"Переход на страницу {next_page_num}...")
                         await page.click(next_page_selector)
                         
                         await asyncio.sleep(random.uniform(3, 5))
                         await page.wait_for_selector('.purch-reestr-tbl-div', timeout=20000)
                         page_num += 1
                    else:
                        logger.info("Следующая страница не найдена (возможно, конец списка).")
                        break
                        
                except Exception as e:
                    logger.warning(f"Ошибка при переходе на следующую страницу: {e}")
                    break
            
            logger.info(f"Всего обработано тендеров: {len(all_tenders)}")
            return all_tenders
            
        except Exception as e:
            logger.error(f"Ошибка при парсинге Сбербанк АСТ: {e}")
            return []
        finally:
            await page.close()
