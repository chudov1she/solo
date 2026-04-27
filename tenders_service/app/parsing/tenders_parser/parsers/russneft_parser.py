import logging
import asyncio
import random
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

class RussNeftParser:
    """Парсер для площадки РуссНефть (tender.russneft.ru)"""
    
    def __init__(self, browser_manager, days_back: int = 1):
        """
        Инициализация парсера РуссНефть
        
        Args:
            browser_manager: Менеджер браузера
            days_back: Количество дней для проверки (по умолчанию 1)
        """
        self.browser_manager = browser_manager
        self.days_back = days_back
        self.platform = "РуссНефть"
        self.base_url = "https://tender.russneft.ru/?limit=all"
        
    def _parse_date(self, date_str: str) -> Optional[str]:
        """Преобразует дату из формата DD.MM.YYYY в ISO"""
        if not date_str or not date_str.strip():
            return None
        try:
            dt = datetime.strptime(date_str.strip(), "%d.%m.%Y")
            return dt.isoformat()
        except ValueError:
            return None

    def _parse_row(self, row) -> Optional[Dict]:
        """
        Парсинг строки таблицы тендеров
        
        Args:
            row: HTML элемент tr
            
        Returns:
            Dict: Словарь с данными тендера или None
        """
        try:
            cols = row.find_all('td')
            # В примере 9 колонок (индексы 0-8)
            # 0: Номер
            # 1: Код (skip)
            # 2: Регион/Компания
            # 3: Дата публ
            # 4: Дата оконч
            # 5: Дата продл
            # 6: Предмет/Ссылка
            # 7: Тип (skip)
            # 8: Док (skip)
            
            if not cols or len(cols) < 7:
                return None
                
            tender_data = {'platform': self.platform}
            
            # 0. Номер тендера (uniknumber)
            # <td class="text-nowrap">111225/КС/1/ОТ</td>
            tender_data['uniknumber'] = cols[0].get_text(strip=True)
            
            # 2. Регион присутствия или группа предприятий (company)
            # <td>Саратовский филиал</td>
            tender_data['company'] = cols[2].get_text(strip=True)
            
            # 3. Дата публикации приглашения (date_published)
            # <td>11.12.2025</td>
            pub_date_str = cols[3].get_text(strip=True)
            
            # Преобразуем дату
            dt_pub = None
            if pub_date_str:
                try:
                    dt_pub = datetime.strptime(pub_date_str, "%d.%m.%Y")
                    tender_data['date_published'] = dt_pub.isoformat()
                    tender_data['date_published_display'] = pub_date_str
                except ValueError:
                    pass

            # 4. Дата окончания приема предложений
            # <td>25.12.2025</td>
            end_date_str = cols[4].get_text(strip=True)
            
            # 5. Дата продления приема предложений (override end_date if present)
            # <td>16.03.2026</td>
            ext_date_str = cols[5].get_text(strip=True)
            
            final_end_date_str = ext_date_str if ext_date_str and ext_date_str.strip() else end_date_str
            
            if final_end_date_str:
                try:
                    dt_end = datetime.strptime(final_end_date_str, "%d.%m.%Y")
                    tender_data['date_to'] = dt_end.isoformat()
                    tender_data['date_to_display'] = final_end_date_str
                except ValueError:
                    pass
            
            # 6. Предмет тендера (name + href)
            # <td><a href="/upload/iblock/..." target="_blank">Лот №... (Заказчик - ...)</a></td>
            name_col = cols[6]
            link = name_col.find('a')
            
            if link:
                tender_data['name'] = link.get_text(strip=True)
                href = link.get('href')
                if href:
                    if href.startswith('/'):
                        tender_data['href'] = f"https://tender.russneft.ru{href}"
                    else:
                        tender_data['href'] = href
            else:
                tender_data['name'] = name_col.get_text(strip=True)
            
            # Цена отсутствует в таблице, ставим 0
            tender_data['price_display'] = "Не указана"
            tender_data['sum'] = 0.0
            
            return tender_data
            
        except Exception as e:
            logger.error(f"Ошибка при парсинге строки РуссНефть: {e}")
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
            
            # Задержка для надежности (как просил пользователь)
            logger.info("Ожидание загрузки таблицы (3-5 сек)...")
            await asyncio.sleep(random.uniform(3, 5))
            
            # Парсинг таблицы
            html_content = await page.content()
            soup = BeautifulSoup(html_content, 'html.parser')
            
            # Ищем строки таблицы
            # Таблица может быть внутри div, но tr уникальны
            # Ищем tr внутри tbody, если есть
            rows = soup.select('tbody tr')
            if not rows:
                 # Если tbody нет, ищем просто tr
                all_rows = soup.find_all('tr')
                # Фильтруем строки из thead (если они есть)
                rows = []
                for r in all_rows:
                    if r.find_parent('thead'):
                        continue
                    # Проверяем, не является ли это строкой заголовка (ищем th)
                    if r.find('th'):
                        continue
                    rows.append(r)
            
            logger.info(f"Найдено строк таблицы: {len(rows)}")
            
            # Дата отсечения (вчера)
            today = datetime.now()
            cutoff_date = today - timedelta(days=self.days_back)
            logger.info(f"Фильтрация по дате публикации: берем тендеры с {cutoff_date.strftime('%d.%m.%Y')}")
            
            all_tenders = []
            filtered_count = 0
            
            for row in rows:
                tender_data = self._parse_row(row)
                if tender_data:
                    # Проверка даты публикации
                    pub_date_str = tender_data.get('date_published')
                    if pub_date_str:
                        try:
                            # pub_date_str в формате ISO (YYYY-MM-DD...)
                            pub_date = datetime.fromisoformat(pub_date_str)
                            
                            # Сравниваем даты (без времени)
                            if pub_date.date() >= cutoff_date.date():
                                all_tenders.append(tender_data)
                            else:
                                filtered_count += 1
                        except ValueError:
                            # Если дата не распарсилась, на всякий случай пропускаем или логируем
                            filtered_count += 1
                    else:
                        # Если даты нет, пропускаем
                        filtered_count += 1
            
            logger.info(f"Всего спарсено тендеров: {len(all_tenders)} (отфильтровано по дате: {filtered_count})")
            return all_tenders
            
        except Exception as e:
            logger.error(f"Ошибка при работе с РуссНефть: {e}")
            return []
        finally:
            await page.close()
