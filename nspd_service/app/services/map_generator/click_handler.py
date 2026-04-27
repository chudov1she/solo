from __future__ import annotations

import asyncio
import logging
import os

logger = logging.getLogger(__name__)


def _ms(name: str, default: int) -> int:
    return int(os.getenv(name, str(default)))


class ClickHandler:
    def __init__(self, page):
        self._page = page

    async def click_cadastral_button(self, cadastral_number: str) -> bool:
        button_clicked = False
        try:
            logger.info("[map.click] trying click for cadastral=%s", cadastral_number)
            await self._page.wait_for_selector(
                "m-accordion",
                timeout=_ms("MAP_CLICK_ACCORDION_TIMEOUT_MS", 45000),
            )
            search_text = f"Земельный участок: {cadastral_number}"
            loc_vis = _ms("MAP_CLICK_LOCATOR_VISIBLE_TIMEOUT_MS", 30000)
            try:
                logger.info("[map.click] strategy=full_label")
                locator = self._page.locator("m-accordion").locator(f'button:has-text("{search_text}")')
                await locator.wait_for(state="visible", timeout=loc_vis)
                await locator.scroll_into_view_if_needed()
                await locator.click()
                button_clicked = True
            except Exception:
                try:
                    logger.info("[map.click] strategy=cadastral_only")
                    locator = self._page.locator("m-accordion").locator(f'button:has-text("{cadastral_number}")')
                    await locator.wait_for(state="visible", timeout=loc_vis)
                    await locator.scroll_into_view_if_needed()
                    await locator.click()
                    button_clicked = True
                except Exception:
                    try:
                        logger.info("[map.click] strategy=first_accordion_item")
                        locator = self._page.locator("m-accordion").locator("button.accordion-item.clickable").first
                        await locator.wait_for(state="visible", timeout=loc_vis)
                        txt = await locator.text_content()
                        if txt and (cadastral_number in txt or search_text in txt):
                            await locator.scroll_into_view_if_needed()
                            await locator.click()
                            button_clicked = True
                    except Exception:
                        pass
            if button_clicked:
                await asyncio.sleep(3)
                logger.info("[map.click] click success cadastral=%s", cadastral_number)
        except Exception:
            try:
                await self._page.click(f"text={cadastral_number}", timeout=_ms("MAP_CLICK_TEXT_TIMEOUT_MS", 20000))
                await asyncio.sleep(3)
                button_clicked = True
                logger.info("[map.click] fallback click success cadastral=%s", cadastral_number)
            except Exception:
                button_clicked = False
                logger.warning("[map.click] click failed cadastral=%s", cadastral_number)
        return button_clicked
