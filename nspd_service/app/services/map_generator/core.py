from __future__ import annotations

import importlib
import logging
import os

from app.services.map_generator.click_handler import ClickHandler
from app.services.map_generator.exceptions import MapGeneratorError
from app.services.map_generator.navigation import NavigationHandler
from app.services.map_generator.screenshot import ScreenshotHandler

logger = logging.getLogger(__name__)


class MapGenerator:
    def __init__(self):
        self._playwright = None
        self._browser = None
        self._context = None
        self._page = None
        self._navigation = None
        self._click_handler = None
        self._screenshot_handler = None
        self._service = None

    async def _init_browser(self) -> None:
        try:
            playwright_async_api = importlib.import_module("playwright.async_api")
            async_playwright = getattr(playwright_async_api, "async_playwright")
        except Exception as exc:
            raise MapGeneratorError(f"Playwright import failed: {exc}") from exc

        if self._browser is not None:
            logger.info("[map.pw] _init_browser skipped — browser already running")
            return

        logger.info("[map.pw] Playwright: async_playwright().start()")
        self._playwright = await async_playwright().start()
        headless = os.getenv("PLAYWRIGHT_HEADLESS", "false").lower() in ("1", "true", "yes")
        # Docker / Linux: default Chromium sandbox often fails; small /dev/shm breaks Chrome
        chromium_args = [
            "--no-sandbox",
            "--disable-dev-shm-usage",
            "--disable-gpu",
            "--disable-blink-features=AutomationControlled",
        ]
        logger.info("[map.pw] chromium.launch headless=%s args=%s", headless, chromium_args)
        self._browser = await self._playwright.chromium.launch(
            headless=headless,
            args=chromium_args,
        )
        logger.info("[map.pw] chromium launched")
        # Real Chrome UA + RU locale — datacenter/automation fingerprints often get empty SPA shells on nspd.gov.ru
        user_agent = os.getenv(
            "PLAYWRIGHT_USER_AGENT",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        )
        ua_short = user_agent if len(user_agent) <= 120 else user_agent[:117] + "..."
        logger.info(
            "[map.pw] browser.new_context viewport=1920x1080 locale=ru-RU tz=Europe/Moscow ua=%s",
            ua_short,
        )
        self._context = await self._browser.new_context(
            ignore_https_errors=True,
            viewport={"width": 1920, "height": 1080},
            user_agent=user_agent,
            locale="ru-RU",
            timezone_id="Europe/Moscow",
        )
        logger.info("[map.pw] context.add_init_script (hide webdriver)")
        await self._context.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
        )
        self._page = await self._context.new_page()
        logger.info("[map.pw] context.new_page ok")
        # Defaults apply when explicit timeout is omitted; map flow also sets explicit env-based timeouts.
        nav_ms = int(os.getenv("PLAYWRIGHT_DEFAULT_NAVIGATION_TIMEOUT_MS", "180000"))
        action_ms = int(os.getenv("PLAYWRIGHT_DEFAULT_TIMEOUT_MS", "120000"))
        self._page.set_default_navigation_timeout(nav_ms)
        self._page.set_default_timeout(action_ms)
        logger.info("[map.pw] page default timeouts nav_ms=%s action_ms=%s", nav_ms, action_ms)
        await self._page.set_extra_http_headers(
            {
                "Accept-Language": "ru-RU,ru;q=0.9",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            }
        )
        logger.info("[map.pw] set_extra_http_headers ok")
        if os.getenv("MAP_BROWSER_DEBUG_LOG", "").lower() in ("1", "true", "yes"):
            self._page.on("console", lambda msg: logger.info("[map.pw:console] %s", msg.text))
            self._page.on("pageerror", lambda err: logger.warning("[map.pw:pageerror] %s", err))
            self._page.on(
                "requestfailed",
                lambda req: logger.warning(
                    "[map.pw:requestfailed] %s %s failure=%s",
                    req.method,
                    req.url,
                    req.failure,
                ),
            )
            logger.info("[map.pw] listeners: console, pageerror, requestfailed")
        self._navigation = NavigationHandler(self._page)
        self._click_handler = ClickHandler(self._page)
        self._screenshot_handler = ScreenshotHandler()
        logger.info("[map.pw] handlers attached; init complete")

    async def close(self) -> None:
        logger.info("[map.pw] close() begin")
        if self._context:
            logger.info("[map.pw] context.close()")
            await self._context.close()
        if self._browser:
            logger.info("[map.pw] browser.close()")
            await self._browser.close()
        if self._playwright:
            logger.info("[map.pw] playwright.stop()")
            await self._playwright.stop()
        self._playwright = None
        self._browser = None
        self._context = None
        self._page = None
        self._navigation = None
        self._click_handler = None
        self._screenshot_handler = None
        self._service = None
        logger.info("[map.pw] close() done")

    @property
    def page(self):
        return self._page

    @property
    def navigation(self) -> NavigationHandler:
        if self._navigation is None:
            raise MapGeneratorError("Map generator is not initialized")
        return self._navigation

    @property
    def click_handler(self) -> ClickHandler:
        if self._click_handler is None:
            raise MapGeneratorError("Map generator is not initialized")
        return self._click_handler

    @property
    def screenshot_handler(self) -> ScreenshotHandler:
        if self._screenshot_handler is None:
            raise MapGeneratorError("Map generator is not initialized")
        return self._screenshot_handler
