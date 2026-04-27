import logging
import asyncio
import random
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from bs4 import BeautifulSoup
from ..config import MIN_PRICE

logger = logging.getLogger(__name__)

class EtpComitaParser:
    """Парсер для площадки ЭТП Комита (etp.comita.ru)"""
    
    def __init__(self, browser_manager, days_back: int = 1):
        """
        Инициализация парсера ЭТП Комита
        
        Args:
            browser_manager: Менеджер браузера
            days_back: Количество дней для проверки (по умолчанию 1)
        """
        self.browser_manager = browser_manager
        self.days_back = days_back
        self.platform = "ЭТП Комита"
        self.base_url = "https://etp.comita.ru/allProcedures"
        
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
            
            # Номер закупки
            # <a ui-sref="openProcedure..." class="ng-binding" href="...">18/ОКЭ-РЖДИП/26</a>
            number_elem = card.select_one('div.title a.ng-binding')
            if number_elem:
                tender_data['uniknumber'] = number_elem.get_text(strip=True)
                # Ссылка
                href = number_elem.get('href')
                if href:
                    if href.startswith('/'):
                        tender_data['href'] = f"https://etp.comita.ru{href}"
                    else:
                        tender_data['href'] = href
            
            # Название закупки (описание)
            # <div class="text ng-binding">оказание услуг...</div>
            name_elem = card.select_one('div.text.ng-binding')
            if name_elem:
                tender_data['name'] = name_elem.get_text(strip=True)
                
            # Заказчик
            # <div class="customer"> <span>Заказчик</span> <div class="ng-binding">АО «РЖД-инфраструктурные проекты»</div> </div>
            customer_elem = card.select_one('div.customer div.ng-binding')
            if customer_elem:
                tender_data['company'] = customer_elem.get_text(strip=True)
                
            # Цена
            # <div class="cost ng-scope" ...> <div class="ng-binding">1 696 160,00</div> ... </div>
            price_elem = card.select_one('div.cost div.ng-binding')
            if price_elem:
                price_text = price_elem.get_text(strip=True).replace('\xa0', '').replace(' ', '')
                # Убираем запятую если есть (для float)
                price_text = price_text.replace(',', '.')
                try:
                    tender_data['price_display'] = price_elem.get_text(strip=True)
                    tender_data['sum'] = float(price_text)
                except ValueError:
                    logger.warning(f"Не удалось преобразовать цену: {price_text}")
                    
            # Даты
            # <div class="acceptance-date"> <small>с</small><data ...>05.03.2026 (МСК)</data> </div>
            # <div class="acceptance-date"> <small>до</small><data ...>20.03.2026 11:00 (МСК)</data> </div>
            
            # Дата публикации (первый acceptance-date с data)
            dates = card.select('div.acceptance-date data.ng-binding')
            if len(dates) >= 1:
                pub_date_text = dates[0].get_text(strip=True)
                # Убираем (МСК) и лишнее
                pub_date_text = pub_date_text.replace('(МСК)', '').strip()
                tender_data['date_published_display'] = pub_date_text
                
                # Попытка распарсить дату для сортировки/фильтрации
                try:
                    # Формат может быть dd.MM.yyyy или dd.MM.yyyy HH:mm
                    # Но обычно публикация просто дата
                    # Попробуем найти дату в тексте (первые 10 символов)
                    date_part = pub_date_text[:10]
                    dt = datetime.strptime(date_part, "%d.%m.%Y")
                    tender_data['date_published'] = dt.isoformat()
                except Exception:
                    pass

            # Дата окончания (второй acceptance-date с data)
            if len(dates) >= 2:
                end_date_text = dates[1].get_text(strip=True)
                end_date_text = end_date_text.replace('(МСК)', '').strip()
                tender_data['date_to_display'] = end_date_text
                
                try:
                    # Формат dd.MM.yyyy HH:mm
                    dt = datetime.strptime(end_date_text, "%d.%m.%Y %H:%M")
                    tender_data['date_to'] = dt.isoformat()
                except ValueError:
                    try:
                        # Если вдруг без времени
                        dt = datetime.strptime(end_date_text, "%d.%m.%Y")
                        tender_data['date_to'] = dt.isoformat()
                    except Exception:
                        pass
            
            return tender_data
            
        except Exception as e:
            logger.error(f"Ошибка при парсинге карточки ЭТП Комита: {e}")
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
            await asyncio.sleep(random.uniform(1, 3))
            
            # Ждем загрузки элементов страницы
            # Проверяем, открыт ли фильтр. Если нет, кликаем на кнопку фильтра.
            # Кнопка фильтра: button[title="Расширенный поиск"]
            
            try:
                filter_btn = await page.wait_for_selector('button[title="Расширенный поиск"]', timeout=5000)
                if filter_btn:
                    is_visible = await filter_btn.is_visible()
                    if is_visible:
                        logger.info("Открываем фильтр...")
                        await filter_btn.click()
                        await asyncio.sleep(random.uniform(1, 2))
            except Exception:
                logger.info("Кнопка фильтра не найдена или фильтр уже открыт")
            
            # Заполняем даты
            today = datetime.now()
            start_date = today - timedelta(days=self.days_back)
            
            date_from = start_date.strftime("%d.%m.%Y")
            date_to = today.strftime("%d.%m.%Y")
            
            logger.info(f"Установка диапазона дат: {date_from} - {date_to}")
            
            # Дата начала (s_claimBeginsDate)
            await page.wait_for_selector('#s_claimBeginsDate', timeout=10000)
            await page.fill('#s_claimBeginsDate', date_from)
            await asyncio.sleep(random.uniform(0.5, 1.5))
            
            # Дата окончания (e_claimBeginsDate)
            await page.fill('#e_claimBeginsDate', date_to)
            await asyncio.sleep(random.uniform(0.5, 1.5))
            
            # Цена от (s_lotsPrice)
            logger.info(f"Установка минимальной цены: {MIN_PRICE}")
            await page.fill('#s_lotsPrice', str(MIN_PRICE))
            await asyncio.sleep(random.uniform(0.5, 1.5))
            
            # Нажимаем кнопку "Найти"
            # Кнопка поиска: button[ng-click="$ctrl.filterSearchStart()"]
            # Или по классу btn-primary внутри формы
            logger.info("Запуск поиска...")
            search_btn = await page.wait_for_selector('button[ng-click="$ctrl.filterSearchStart()"]', timeout=5000)
            await search_btn.click()
            
            # Ждем результатов
            logger.info("Ожидание результатов поиска...")
            await asyncio.sleep(random.uniform(2, 4))
            
            # Ждем появления карточек
            try:
                await page.wait_for_selector('div.procedure-item', timeout=10000)
            except Exception:
                logger.warning("Карточки тендеров не появились (возможно ничего не найдено)")
            
            # Парсим карточки
            html_content = await page.content()
            soup = BeautifulSoup(html_content, 'html.parser')
            
            cards = soup.find_all('div', class_='procedure-item')
            logger.info(f"Найдено карточек: {len(cards)}")
            
            all_tenders = []
            for card in cards:
                tender_data = self._parse_card(card)
                if tender_data:
                    # Проверяем дату публикации еще раз (на всякий случай, хотя фильтр уже есть)
                    # Но тут у нас дата текстом, сложнее. Доверимся фильтру сайта.
                    all_tenders.append(tender_data)
            
            logger.info(f"Всего обработано тендеров: {len(all_tenders)}")
            return all_tenders
            
        except Exception as e:
            logger.error(f"Ошибка при парсинге ЭТП Комита: {e}")
            return []
        finally:
            await page.close()
