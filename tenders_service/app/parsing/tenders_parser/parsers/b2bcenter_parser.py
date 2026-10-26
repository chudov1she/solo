"""
Парсер для площадки B2B Center
"""
import os
import re
import logging
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from bs4 import BeautifulSoup
from playwright.async_api import Page

logger = logging.getLogger(__name__)


class B2BCenterParser:
    """Парсер для площадки B2B Center"""
    
    def __init__(
        self,
        browser_manager,
        black_list: List[str] = None,
        white_list: List[str] = None,
        days_back: int = 1,
        login: Optional[str] = None,
        password: Optional[str] = None,
    ):
        """
        Инициализация парсера B2B Center
        
        Args:
            browser_manager: Менеджер браузера
            black_list: Черный список ключевых слов
            white_list: Белый список ключевых слов
            days_back: Количество дней назад для парсинга (по умолчанию 1 - вчера и сегодня)
            login: Email/логин (если None — берётся из env B2BCENTER_LOGIN)
            password: Пароль (если None — берётся из env B2BCENTER_PASSWORD)
        """
        self.browser_manager = browser_manager
        self.black_list = [word.lower() for word in (black_list or [])]
        self.white_list = [word.lower() for word in (white_list or [])]
        self.days_back = days_back
        self._login = (login if login is not None else (os.getenv("B2BCENTER_LOGIN") or "")).strip()
        self._password = (password if password is not None else (os.getenv("B2BCENTER_PASSWORD") or "")).strip()
        self.platform = "B2B Center"
        # Не ограничиваемся поиском только по слову "оценка":
        # тематический отбор далее делает pipeline regex/LLM.
        # order_dir=0 — как на сайте; листинг листается через &from=0,20,40,… (не &page=).
        self.base_url = (
            "https://www.b2b-center.ru/market/?searching=1&company_type=2&price_currency=0"
            "&date=1&trade=all&order_by=1&order_dir=0"
        )
        self._page_size = 20
        self._max_list_chunks = 30  # до 600 позиций в ленте
    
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
            date_text = date_text.strip()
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
            card: BeautifulSoup элемент карточки (tr)
            
        Returns:
            Optional[Dict]: Данные тендера или None если не подходит
        """
        try:
            tds = card.find_all("td")
            if len(tds) < 4:
                return None

            # Компания (td[1])
            company = tds[1].get_text().strip()
            if not company:
                company = "Не указано"
            
            # Название и ссылка (td[0])
            name_elem = tds[0]
            name_div = name_elem.find("div", {"class": "search-results-title-desc"})
            name = name_div.get_text().strip() if name_div else ""
            if not name:
                name = "Не указано"
            
            # Ссылка
            href = ""
            link_elem = name_elem.find("a")
            if link_elem:
                href_path = link_elem.get("href", "")
                if href_path:
                    if "rosatom.rts-tender" in href_path or href_path.startswith("http"):
                        href = href_path
                    else:
                        href = "https://www.b2b-center.ru/" + href_path.lstrip("/")
            
            # Уникальный номер - извлекаем все цифры из текста ссылки
            uniknumber = None
            if link_elem:
                link_text = link_elem.get_text().strip()
                numbers = re.findall(r'\d+', link_text)
                if numbers:
                    uniknumber = "".join(numbers)
            
            # Дата публикации (td[2]) - для фильтрации по days_back
            date_from_text = tds[2].get_text().strip()
            # Берем первую часть (дату до пробела)
            date_from_text = date_from_text.split()[0] if date_from_text.split() else ""
            date_from_obj = None
            
            if date_from_text:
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
                logger.debug(f"Тендер '{name}' пропущен: дата публикации {date_from_obj.date()} раньше {date_from_limit.date()}")
                return None
            
            # Дата окончания (td[3])
            date_to_text = tds[3].get_text().strip()
            # Берем первую часть (дату до пробела)
            date_to_text = date_to_text.split()[0] if date_to_text.split() else ""
            date_to_obj = None
            date_to = None
            date_to_display = "Не указана"
            
            if date_to_text:
                date_to_obj = self._parse_date(date_to_text)
                if date_to_obj:
                    date_to = date_to_obj.strftime("%d.%m.%Y")
                    # Пробуем извлечь время из текста
                    time_match = re.search(r'(\d{2}):(\d{2})', tds[3].get_text().strip())
                    if time_match:
                        hour, minute = time_match.groups()
                        date_to_display = f"{date_to} {hour}:{minute}"
                    else:
                        date_to_display = date_to
            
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
            logger.error(f"Ошибка парсинга карточки B2B Center: {e}")
            return None

    @staticmethod
    def _extract_tender_key(href: str, uniknumber: Optional[str]) -> str:
        """
        Стабильный ключ тендера для дедупликации:
        1) tender-<id> из URL,
        2) uniknumber,
        3) нормализованный href без hash/query.
        """
        href = (href or "").strip()
        m = re.search(r"tender-(\d+)", href, flags=re.IGNORECASE)
        if m:
            return f"tender:{m.group(1)}"
        if uniknumber:
            return f"unik:{uniknumber}"
        if href:
            # Убираем hash и query, т.к. sqh/tsid меняются при той же процедуре.
            clean = href.split("#", 1)[0].split("?", 1)[0].rstrip("/")
            return f"href:{clean}"
        return ""

    @staticmethod
    def _is_recommended_card(card) -> bool:
        """
        «РЕКОМЕНДОВАНО» — промо-карточки на B2B Center. Их даты не отражают реальную
        свежесть лота, поэтому они мешают сортировке «по дате» и должны быть исключены.
        """
        label = card.find(attrs={"data-label": "success"})
        if not label:
            return False
        text = (label.get_text() or "").strip().upper()
        return "РЕКОМЕНДОВАНО" in text

    @staticmethod
    async def _is_logged_in(page: Page) -> bool:
        """Авторизованная сессия: в шапке есть «Личный кабинет»."""
        personal = page.locator('a[data-xid="header-personal"]')
        return await personal.count() > 0 and await personal.first.is_visible()

    async def _ensure_authenticated(self, page: Page) -> None:
        """
        Открывает маркет, при необходимости логинится через ajax-модалку (#auth_ajax_modal_trigger).
        Если уже вошли — ничего не делает.
        """
        if await self._is_logged_in(page):
            logger.info("B2B Center: уже авторизованы, пропускаем вход")
            return

        if not self._login or not self._password:
            logger.warning(
                "B2B Center: нет сессии и не заданы учётные данные "
                "(B2BCENTER_LOGIN / B2BCENTER_PASSWORD или config_json). "
                "Пагинация может не работать."
            )
            return

        logger.info("B2B Center: выполняем вход через модальное окно")
        try:
            await page.click("#auth_ajax_modal_trigger", timeout=15_000)
        except Exception as e:
            logger.error("B2B Center: не удалось открыть форму входа: %s", e)
            return

        try:
            await page.wait_for_selector("#login_control", state="visible", timeout=25_000)
            await page.wait_for_selector("#password_control", state="visible", timeout=10_000)
            await page.wait_for_selector("#enter_button", state="visible", timeout=10_000)
        except Exception as e:
            logger.error("B2B Center: форма входа не появилась: %s", e)
            return

        # AjaxLogin.init.js подгружается после открытия модалки — короткая пауза,
        # без длинного sleep и без посимвольного ввода (он даёт ощущение «висит перед Войти»).
        await page.wait_for_timeout(350)
        try:
            await page.wait_for_function(
                "() => {"
                " const b = document.querySelector('#enter_button');"
                " if (!b) return false;"
                " if (b.hasAttribute('disabled')) return false;"
                " const aria = b.getAttribute('aria-disabled');"
                " if (aria === 'true') return false;"
                " return true;"
                "}",
                timeout=8_000,
            )
        except Exception:
            pass

        login_input = page.locator("#login_control")
        pass_input = page.locator("#password_control")
        try:
            await login_input.click()
            await login_input.fill(self._login)
            await pass_input.click()
            await pass_input.fill(self._password)
        except Exception as e:
            logger.error("B2B Center: не удалось заполнить форму входа: %s", e)
            return

        try:
            remember = page.locator('input[name="login_form[remember_me]"]')
            if await remember.count() > 0 and not await remember.first.is_checked():
                await remember.first.check()
        except Exception:
            pass

        enter_btn = page.locator("#enter_button")
        try:
            await enter_btn.scroll_into_view_if_needed()
        except Exception:
            pass

        # Ждём POST к серверу аутентификации после клика; если он не уходит — пробуем submit формы.
        try:
            async with page.expect_response(
                lambda r: "credentials_ajax_login.html" in r.url and r.request.method == "POST",
                timeout=15_000,
            ) as resp_info:
                try:
                    await enter_btn.click(timeout=8_000)
                except Exception as e:
                    logger.warning(
                        "B2B Center: обычный click по #enter_button не прошёл (%s), пробуем dispatch_event",
                        e,
                    )
                    await enter_btn.dispatch_event("click")
            resp = await resp_info.value
            logger.info("B2B Center: ответ авторизации %s %s", resp.status, resp.url)
        except Exception as e:
            logger.warning(
                "B2B Center: клик по «Войти» не дал POST на credentials_ajax_login.html: %s; "
                "пробуем сабмитнуть форму через JS",
                e,
            )
            try:
                submitted = await page.evaluate(
                    """
                    () => {
                        const f = document.querySelector('form.ajax-auth-form')
                              || document.querySelector('form[action*="credentials_ajax_login"]');
                        if (!f) return false;
                        if (window.jQuery) { window.jQuery(f).trigger('submit'); return true; }
                        if (typeof f.requestSubmit === 'function') { f.requestSubmit(); return true; }
                        f.submit();
                        return true;
                    }
                    """
                )
                logger.info("B2B Center: запасной submit формы: %s", submitted)
            except Exception as e2:
                logger.error("B2B Center: submit формы не удался: %s", e2)

        try:
            await page.wait_for_function(
                "() => {"
                " const p = document.querySelector('a[data-xid=\"header-personal\"]');"
                " return !!(p && p.offsetParent !== null);"
                "}",
                timeout=45_000,
            )
        except Exception as e:
            # Подсказываем по ошибкам валидации/авторизации, если они отрисовались.
            try:
                error_text = await page.evaluate(
                    """
                    () => {
                        const nodes = document.querySelectorAll('.form-validate-msg, .error-form, .b-error, .alert');
                        return Array.from(nodes)
                            .map(n => (n.innerText || '').trim())
                            .filter(Boolean)
                            .slice(0, 5)
                            .join(' | ');
                    }
                    """
                )
            except Exception:
                error_text = ""
            logger.error(
                "B2B Center: вход не подтвердился по шапке: %s%s",
                e,
                f" | сообщения формы: {error_text}" if error_text else "",
            )
            return

        logger.info("B2B Center: вход выполнен")
        await page.wait_for_timeout(800)
    
    async def parse(self) -> List[Dict]:
        """
        Основной метод парсинга
        
        Returns:
            List[Dict]: Список распарсенных тендеров
        """
        logger.info("Запуск парсера B2B Center")
        
        page = await self.browser_manager.new_page()
        all_tenders = []
        
        try:
            # Сначала открываем маркет (первая порция без from=) — в шапке «Войти» / модалка; после входа листинг через from=.
            logger.info("B2B Center: загрузка маркета для проверки сессии / входа")
            await page.goto(self.base_url + "#search-result", wait_until="domcontentloaded", timeout=60_000)
            await page.wait_for_timeout(1200)
            await self._ensure_authenticated(page)

            seen_keys: set[str] = set()
            prev_page_signature: tuple[str, ...] | None = None
            for chunk_idx in range(self._max_list_chunks):
                from_offset = chunk_idx * self._page_size
                if from_offset == 0:
                    url = f"{self.base_url}#search-result"
                else:
                    url = f"{self.base_url}&from={from_offset}#search-result"
                logger.info(f"\n{'='*50}")
                logger.info(f"Обработка чанка листинга from={from_offset} (шаг {chunk_idx + 1}/{self._max_list_chunks})")
                logger.info(f"{'='*50}")
                logger.info(f"Переход: {url}")

                await page.goto(url, wait_until='domcontentloaded', timeout=60000)
                try:
                    await page.wait_for_selector('tbody', timeout=30000)
                except Exception as e:
                    logger.warning(f"Не удалось загрузить таблицу (from={from_offset}): {e}")
                    break

                html_content = await page.content()
                soup = BeautifulSoup(html_content, 'html.parser')
                tbody = soup.find("tbody")
                if not tbody:
                    logger.warning(f"Не найден tbody (from={from_offset})")
                    break

                all_cards = tbody.find_all("tr")
                # Исключаем промо-карточки «РЕКОМЕНДОВАНО»: их даты ненадёжны,
                # а сами они мешают как пагинации (сигнатура), так и фильтрации по days_back.
                cards = [c for c in all_cards if not self._is_recommended_card(c)]
                skipped_recommended = len(all_cards) - len(cards)
                logger.info(
                    f"Найдено карточек (from={from_offset}): {len(cards)}"
                    + (f" (пропущено РЕКОМЕНДОВАНО: {skipped_recommended})" if skipped_recommended else "")
                )
                if not cards:
                    break

                # Сигнатура страницы по первым tender-id; если повторяется — пагинация не работает.
                page_signature: list[str] = []
                for card in cards[:10]:
                    a = card.find("a", href=True)
                    href = a.get("href", "") if a else ""
                    key = self._extract_tender_key(href, None)
                    if key:
                        page_signature.append(key)
                sig_tuple = tuple(page_signature)
                if prev_page_signature is not None and sig_tuple and sig_tuple == prev_page_signature:
                    logger.info(
                        f"from={from_offset}: сигнатура совпала с предыдущей. "
                        "Останавливаем парсинг (повтор выдачи)."
                    )
                    break
                prev_page_signature = sig_tuple

                added = 0
                for j, card in enumerate(cards, 1):
                    tender_data = self._parse_card(card)
                    if not tender_data:
                        continue

                    href = str(tender_data.get("href") or "").strip()
                    uniknumber = str(tender_data.get("uniknumber") or "").strip() or None
                    tender_key = self._extract_tender_key(href, uniknumber)
                    if tender_key and tender_key in seen_keys:
                        continue
                    if tender_key:
                        seen_keys.add(tender_key)
                    all_tenders.append(tender_data)
                    added += 1
                    logger.debug(
                        f"  [from={from_offset}-{j}] Добавлен тендер: "
                        f"{tender_data.get('name')[:50]}..."
                    )

                if added == 0:
                    break
                await page.wait_for_timeout(800)
            
            logger.info(f"\n✓ Всего успешно распарсено тендеров: {len(all_tenders)}")
            return all_tenders
        finally:
            await page.close()
