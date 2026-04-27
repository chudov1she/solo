import logging
import asyncio
import random
import re
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from urllib.parse import quote
from bs4 import BeautifulSoup
from playwright.async_api import Page
from ..config import MIN_PRICE

logger = logging.getLogger(__name__)

class ZakupkiGovParser:
    """Парсер для площадки Zakupki.gov.ru"""
    
    def __init__(self, browser_manager, days_back: int = 1):
        """
        Инициализация парсера Zakupki.gov.ru
        
        Args:
            browser_manager: Менеджер браузера
            days_back: Количество дней назад для парсинга
        """
        self.browser_manager = browser_manager
        self.days_back = days_back
        self.platform = "Zakupki.gov.ru"
        # Базовый URL для поиска (сортировка по обновлению, чтобы свежие были сверху)
        self.base_url = "https://zakupki.gov.ru/epz/order/extendedsearch/results.html"
        self.domain = "https://zakupki.gov.ru"

    async def parse(self) -> List[Dict]:
        """
        Основной метод парсинга
        
        Returns:
            List[Dict]: Список найденных тендеров
        """
        logger.info(f"Запуск парсера {self.platform}, days_back={self.days_back}")
        
        # Ключевые слова для поиска
        keywords = [
            # Оценка
            "оценка",
            "оценочные услуги",
            "оценочная деятельность",
            "определение рыночной стоимости",
            "рыночная оценка",
            
            # Исследование рынка
            "исследование рынка",
            "анализ рынка",
            "обзор рынка",
            "маркетинговое исследование",
            "мониторинг цен",
            "ценовой мониторинг",
            "изучение спроса",
            "анализ конкурентов",
            "конъюнктура рынка",
            
            # Бизнес-планирование и финансы
            "бизнес-план",
            "финансовая модель",
            "ТЭО",
            "технико-экономическое обоснование",
            "инвестиционный проект",
            "инвестиционный меморандум",
            "финансово-экономическое обоснование"
        ]
        
        all_tenders_map = {} # Используем словарь для дедупликации по номеру тендера
        
        page = await self.browser_manager.new_page()
        
        try:
            # Вычисляем диапазон дат
            date_to = datetime.now()
            date_from = date_to - timedelta(days=self.days_back)
            
            date_to_str = date_to.strftime('%d.%m.%Y')
            date_from_str = date_from.strftime('%d.%m.%Y')
            
            logger.info(f"Ищем тендеры с {date_from_str} по {date_to_str}")
            
            for keyword in keywords:
                logger.info(f"Поиск по ключевому слову: '{keyword}'")
                
                page_num = 1
                stop_parsing = False
                
                while not stop_parsing:
                    # Формируем URL страницы с параметрами из запроса пользователя
                    # searchString={keyword}
                    
                    encoded_keyword = quote(keyword)
                    
                    url = (
                        f"{self.base_url}?"
                        f"searchString={encoded_keyword}&"
                        f"morphology=on&"
                        f"search-filter=%D0%94%D0%B0%D1%82%D0%B5+%D1%80%D0%B0%D0%B7%D0%BC%D0%B5%D1%89%D0%B5%D0%BD%D0%B8%D1%8F&"
                        f"pageNumber={page_num}&"
                        f"sortDirection=false&"
                        f"recordsPerPage=_50&"
                        f"showLotsInfoHidden=false&"
                        f"sortBy=UPDATE_DATE&"
                        f"fz44=on&fz223=on&af=on&"
                        f"priceFromGeneral={MIN_PRICE}&"
                        f"currencyIdGeneral=-1&"
                        f"publishDateFrom={date_from_str}&"
                        f"publishDateTo={date_to_str}"
                    )
                    
                    logger.info(f"Загрузка страницы {page_num} (keyword='{keyword}'): {url}")
                    
                    try:
                        await page.goto(url, wait_until='domcontentloaded', timeout=60000)
                        # Небольшая задержка для имитации пользователя
                        await asyncio.sleep(random.uniform(2, 4))
                    except Exception as e:
                        logger.error(f"Ошибка загрузки страницы {page_num}: {e}")
                        break
                    
                    # Прокручиваем страницу до низа, чтобы убедиться, что все элементы загрузились (включая пагинатор)
                    await page.evaluate("window.scrollTo(0, document.body.scrollHeight);")
                    # Небольшая пауза после скролла
                    await page.wait_for_timeout(500)
                    
                    content = await page.content()
                    soup = BeautifulSoup(content, 'html.parser')
                    
                    # Ищем блоки с тендерами
                    tender_blocks = soup.find_all('div', class_='search-registry-entry-block')
                    
                    if not tender_blocks:
                        logger.info(f"На странице {page_num} не найдено тендеров по запросу '{keyword}'. Переход к следующему слову.")
                        break
                    
                    logger.info(f"На странице {page_num} найдено {len(tender_blocks)} блоков.")
                    
                    page_new_tenders_count = 0
                    
                    for block in tender_blocks:
                        try:
                            tender_data = self._parse_tender_block(block)
                            if not tender_data:
                                continue
                                
                            # Добавляем в словарь для дедупликации
                            tender_number = tender_data.get('number')
                            if tender_number and tender_number not in all_tenders_map:
                                all_tenders_map[tender_number] = tender_data
                                page_new_tenders_count += 1
                                
                        except Exception as e:
                            logger.error(f"Ошибка при обработке блока тендера: {e}")
                            continue
                    
                    logger.info(f"Добавлено {page_new_tenders_count} новых (уникальных) тендеров с страницы {page_num}")
                    
                    # Проверка на наличие следующей страницы
                    # Структура пагинатора (из предоставленного HTML):
                    # <a href="javascript:goToPage(4)" data-pagenumber="4" class="paginator-button paginator-button-next">
                    #    <img src="/epz/static/img/icons/arrow-prime.svg" alt="">
                    # </a>
                    
                    next_page_exists = False
                    
                    # 1. Ищем кнопку "Следующая страница" по классу 'paginator-button-next'
                    next_button = soup.find('a', class_='paginator-button-next')
                    if next_button:
                        next_page_exists = True
                        logger.info(f"Найдена кнопка следующей страницы: {next_button.get('href')}")
                    else:
                        # 2. Если кнопки нет, ищем по data-pagenumber
                        next_page_num = page_num + 1
                        next_link = soup.find('a', attrs={'data-pagenumber': str(next_page_num)})
                        if next_link:
                            next_page_exists = True
                            logger.info(f"Найдена ссылка на страницу {next_page_num}")

                    # Если пагинатора нет вообще, и тендеров меньше 50 - значит это единственная страница
                    if not next_page_exists:
                         if len(tender_blocks) < 50:
                             logger.info(f"Следующая страница не найдена и тендеров < 50 ({len(tender_blocks)}), считаем что это конец.")
                             break
                         else:
                             # Если пагинатора нет, но тендеров 50 - странно, но попробуем следующую страницу на всякий случай
                             logger.info("Явной ссылки нет, но страница полная (50). Пробуем следующую страницу наугад.")
                             next_page_exists = True 
                        
                    page_num += 1
            
            tenders = list(all_tenders_map.values())
            logger.info(f"Парсинг завершен. Всего найдено {len(tenders)} уникальных тендеров.")
            return tenders
            
        except Exception as e:
            logger.error(f"Критическая ошибка при парсинге Zakupki.gov.ru: {e}")
            return tenders
        finally:
            await page.close()

    def _parse_tender_block(self, block) -> Optional[Dict]:
        """Парсинг одного блока тендера"""
        try:
            # Номер и ссылка
            number_tag = block.find('div', class_='registry-entry__header-mid__number')
            if not number_tag:
                return None
            
            link_tag = number_tag.find('a')
            if not link_tag:
                return None
                
            number = link_tag.get_text(strip=True).replace('№', '').strip()
            href = link_tag.get('href')
            link = f"{self.domain}{href}" if href.startswith('/') else href
            
            # Название (Объект закупки)
            # Ищем блок с заголовком "Объект закупки"
            name = ""
            body_title = block.find('div', class_='registry-entry__body-title', string=re.compile(r'Объект закупки', re.I))
            if body_title:
                # Значение лежит в следующем div с классом registry-entry__body-value
                # Но в HTML структуре они могут быть соседями внутри registry-entry__body-block
                parent_block = body_title.parent
                value_div = parent_block.find('div', class_='registry-entry__body-value')
                if value_div:
                    name = value_div.get_text(strip=True)
            
            # Заказчик
            customer = ""
            customer_title = block.find('div', class_='registry-entry__body-title', string=re.compile(r'Заказчик', re.I))
            if customer_title:
                parent_block = customer_title.parent
                customer_div = parent_block.find('div', class_='registry-entry__body-href')
                if customer_div:
                    customer = customer_div.get_text(strip=True)
            
            # Цена
            price = 0
            price_block = block.find('div', class_='price-block__value')
            if price_block:
                price_text = price_block.get_text(strip=True)
                # Очистка цены: "199 000,00 ₽" -> 199000.00
                price_clean = re.sub(r'[^\d,]', '', price_text).replace(',', '.')
                try:
                    price = float(price_clean)
                except ValueError:
                    price = 0

            # Даты
            publish_date = None
            update_date = None
            end_date = None
            
            # Парсим блок с датами
            data_block = block.find('div', class_='data-block')
            if data_block:
                # Размещено
                pub_title = data_block.find('div', class_='data-block__title', string=re.compile(r'Размещено', re.I))
                if pub_title:
                    pub_val = pub_title.find_next_sibling('div', class_='data-block__value') or \
                              pub_title.parent.find('div', class_='data-block__value') # иногда они в одном col
                    if pub_val:
                        publish_date = pub_val.get_text(strip=True)
                
                # Обновлено
                upd_title = data_block.find('div', class_='data-block__title', string=re.compile(r'Обновлено', re.I))
                if upd_title:
                    upd_val = upd_title.find_next_sibling('div', class_='data-block__value') or \
                              upd_title.parent.find('div', class_='data-block__value')
                    if upd_val:
                        update_date = upd_val.get_text(strip=True)
                
                # Окончание подачи
                end_title = data_block.find('div', class_='data-block__title', string=re.compile(r'Окончание подачи', re.I))
                if end_title:
                    end_val = end_title.find_next_sibling('div', class_='data-block__value') or \
                              end_title.parent.find('div', class_='data-block__value')
                    if end_val:
                        end_date = end_val.get_text(strip=True)

            return {
                "number": number,
                "name": name,
                "url": link,
                "sum": price,
                "customer": customer,
                "publish_date": publish_date,
                "update_date": update_date,
                "end_date": end_date
            }
            
        except Exception as e:
            logger.error(f"Ошибка парсинга блока: {e}")
            return None

    def _parse_date(self, date_str: str) -> Optional[datetime]:
        """Парсинг даты из строки формата DD.MM.YYYY"""
        if not date_str:
            return None
        try:
            return datetime.strptime(date_str, "%d.%m.%Y")
        except ValueError:
            return None
