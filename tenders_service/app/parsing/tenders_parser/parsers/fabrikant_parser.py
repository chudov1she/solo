import logging
import asyncio
import random
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from bs4 import BeautifulSoup
from ..config import MIN_PRICE

logger = logging.getLogger(__name__)

class FabrikantParser:
    """Парсер для площадки Фабрикант (fabrikant.ru)"""
    
    def __init__(self, browser_manager, days_back: int = 1):
        """
        Инициализация парсера Фабрикант
        
        Args:
            browser_manager: Менеджер браузера
            days_back: Количество дней назад для парсинга
        """
        self.browser_manager = browser_manager
        self.days_back = days_back
        self.platform = "Фабрикант"
        self.base_url = "https://www.fabrikant.ru/procedure/search"

    def _parse_card(self, card) -> Optional[Dict]:
        """
        Парсинг одной карточки тендера
        
        Args:
            card: BeautifulSoup элемент карточки (div[data-slot="card"])
            
        Returns:
            Dict: Данные тендера или None
        """
        try:
            tender_data = {}
            tender_data['platform'] = self.platform
            
            # --- Номер ---
            # Ищем внутри span с текстом "№"
            number_span = card.find('span', string=lambda text: text and '№' in text)
            if number_span:
                tender_data['uniknumber'] = number_span.get_text().strip()
            else:
                # Альтернативный поиск по структуре из примера
                # <span class="text-bali-hai-700 mr-2 whitespace-nowrap font-medium">№ 5511750-1</span>
                number_elem = card.select_one('span.text-bali-hai-700.mr-2.whitespace-nowrap.font-medium')
                if number_elem:
                    tender_data['uniknumber'] = number_elem.get_text().strip()
                else:
                    return None # Без номера не берем
            
            # --- Ссылка и Название ---
            # <a data-slot="anchor" href="...">Название</a>
            anchor = card.find('a', attrs={'data-slot': 'anchor'})
            if anchor:
                tender_data['name'] = anchor.get_text().strip()
                href = anchor.get('href')
                if href:
                    if href.startswith('http'):
                        tender_data['href'] = href
                    else:
                        tender_data['href'] = f"https://fabrikant.ru{href}"
            else:
                return None
                
            # --- Организатор ---
            # Ищем текст "Организатор", затем следующий элемент
            organizer_label = card.find('div', string="Организатор")
            if organizer_label:
                # Соседний элемент
                organizer_value = organizer_label.find_next_sibling('div')
                if organizer_value:
                    tender_data['company'] = organizer_value.get_text().strip()
                else:
                    tender_data['company'] = "Не указан"
            else:
                tender_data['company'] = "Не указан"
                
            # --- Цена ---
            # 800 000,00 RUB
            # <div data-slot="text" class="font-heading text-base font-bold">800&nbsp;000<span ...>,00 RUB</span></div>
            # Ищем блок с ценой. Обычно он справа внизу или по структуре.
            # В примере: div.font-heading.text-base.font-bold
            price_div = card.select_one('div.font-heading.text-base.font-bold')
            if price_div:
                price_text = price_div.get_text(strip=True).replace('\xa0', '').replace('&nbsp;', '')
                tender_data['price_display'] = price_text
                
                # Парсинг суммы
                try:
                    # Убираем RUB и запятые/пробелы
                    clean_price = price_text.replace('RUB', '').replace(' ', '').replace(',', '.')
                    # Если есть копейки через запятую, например "800000,00", то replace ',' -> '.' сделает "800000.00"
                    # Но в примере "800000,00 RUB" -> "800000.00"
                    tender_data['sum'] = float(clean_price)
                except:
                    tender_data['sum'] = None
            else:
                tender_data['sum'] = None
                tender_data['price_display'] = "Не указана"
                
            # --- Даты ---
            # Дата публикации
            pub_date_label = card.find('div', string="Дата публикации")
            if pub_date_label:
                pub_date_val = pub_date_label.find_next_sibling('div')
                if pub_date_val:
                    date_str = pub_date_val.get_text().strip()
                    tender_data['date_published_display'] = date_str
                    try:
                        # 06.03.2026 15:01
                        dt = datetime.strptime(date_str, "%d.%m.%Y %H:%M")
                        tender_data['date_published'] = dt.strftime("%Y-%m-%d")
                    except:
                        pass
            
            # Дата окончания приёма заявок
            end_date_label = card.find('div', string="Дата окончания приёма заявок")
            if end_date_label:
                end_date_val = end_date_label.find_next_sibling('div')
                if end_date_val:
                    date_str = end_date_val.get_text().strip()
                    tender_data['date_to_display'] = date_str
                    try:
                        dt = datetime.strptime(date_str, "%d.%m.%Y %H:%M")
                        tender_data['date_to'] = dt.strftime("%Y-%m-%d")
                    except:
                        pass
                        
            return tender_data
            
        except Exception as e:
            logger.error(f"Ошибка при парсинге карточки Фабрикант: {e}")
            return None

    async def parse(self) -> List[Dict]:
        """
        Основной метод парсинга
        
        Returns:
            List[Dict]: Список найденных тендеров
        """
        logger.info("Запуск парсера Фабрикант")
        
        page = await self.browser_manager.new_page()
        
        try:
            # Вычисляем даты
            today = datetime.now()
            start_date = today - timedelta(days=self.days_back)
            
            date_from_str = start_date.strftime("%Y-%m-%d")
            date_to_str = today.strftime("%Y-%m-%d")
            
            # Формируем URL с параметрами
            # query=%D0%BE%D1%86%D0%B5%D0%BD%D0%BA -> это "оценк" URL-encoded
            # Можно передать параметры через params, но проще собрать строку, если структура жесткая
            url = (
                f"{self.base_url}?"
                f"date_publication_from={date_from_str}&"
                f"date_publication_to={date_to_str}&"
                f"page_number=1&"
                f"price_from={MIN_PRICE}.00&"
                f"query=оценк&"
                f"page_limit=40"
            )
            
            logger.info(f"Переход на страницу: {url}")
            await page.goto(url, wait_until='domcontentloaded', timeout=60000)
            
            # Ждем загрузки карточек
            # Селектор карточки: div[data-slot="card"]
            logger.info("Ожидание загрузки результатов...")
            try:
                await page.wait_for_selector('div[data-slot="card"]', timeout=20000)
            except:
                logger.warning("Карточки не найдены или таймаут ожидания.")
                # Возможно, ничего не найдено. Проверим наличие текста "Ничего не найдено" или подобного, если нужно.
                # Но пока просто вернем пустой список, если таймаут
                return []
            
            await asyncio.sleep(random.uniform(2, 4))
            
            # Парсим контент
            html_content = await page.content()
            soup = BeautifulSoup(html_content, 'html.parser')
            
            cards = soup.find_all('div', attrs={'data-slot': 'card'})
            logger.info(f"Найдено карточек: {len(cards)}")
            
            all_tenders = []
            for card in cards:
                tender_data = self._parse_card(card)
                if tender_data:
                    all_tenders.append(tender_data)
            
            logger.info(f"Всего обработано тендеров: {len(all_tenders)}")
            return all_tenders
            
        except Exception as e:
            logger.error(f"Ошибка при парсинге Фабрикант: {e}")
            return []
        finally:
            await page.close()
