from __future__ import annotations

import asyncio
import logging
import os
from pathlib import Path
from typing import Optional

from app.services.map_generator.core import MapGenerator
from app.services.map_generator.exceptions import CadastralPlotNotFoundError, MapGeneratorError

logger = logging.getLogger(__name__)


def _zoom_timeout_ms() -> int:
    return int(os.getenv("MAP_ZOOM_CONTROL_TIMEOUT_MS", "15000"))


class MapGeneratorService:
    def __init__(self, generator: MapGenerator):
        self._generator = generator

    async def generate_map(
        self,
        cadastral_number: str,
        coordinates: Optional[dict] = None,
        output_dir: Optional[Path] = None,
    ) -> Optional[Path]:
        _ = coordinates
        last_error: Exception | None = None
        for attempt in range(1, 4):
            try:
                if self._generator._browser is None:
                    logger.info("[map] ensure browser (first use this attempt)")
                    await self._generator._init_browser()

                output_dir = self._generator.screenshot_handler.prepare_output_dir(output_dir)
                map_file = self._generator.screenshot_handler.get_map_file_path(output_dir, cadastral_number)
                safe = cadastral_number.replace(":", "_")
                logger.info(
                    "[map] start cadastral=%s output=%s attempt=%s/3",
                    cadastral_number,
                    map_file,
                    attempt,
                )

                logger.info("[map] step=open_map_page")
                await self._generator.navigation.open_map_page(debug_dir=output_dir, debug_label=safe)
                logger.info("[map] step=search_cadastral_number")
                await self._generator.navigation.search_cadastral_number(
                    cadastral_number,
                    debug_dir=output_dir,
                    debug_label=safe,
                )
                logger.info("[map] step=wait_for_search_results")
                await self._generator.navigation.wait_for_search_results()
                logger.info("[map] step=save_debug_html")
                await self._generator.navigation.save_debug_html(output_dir, safe)

                logger.info("[map] step=click_cadastral_button")
                clicked = await self._generator.click_handler.click_cadastral_button(cadastral_number)
                if not clicked:
                    raise CadastralPlotNotFoundError(f"Кадастровый участок {cadastral_number} не найден")

                logger.info("[map] step=wait_for_map_load")
                await self._generator.navigation.wait_for_map_load()
                try:
                    zt = _zoom_timeout_ms()
                    logger.info("[map] step=zoom_out (tooltip path) timeout_ms=%s", zt)
                    zoom_out_button = self._generator.page.locator(
                        'zoom-control m-tooltip[content*="Уменьшить"] m-button'
                    ).first
                    await zoom_out_button.wait_for(state="visible", timeout=zt)
                    await zoom_out_button.click()
                    await asyncio.sleep(0.5)
                    await zoom_out_button.click()
                    await asyncio.sleep(0.5)
                    logger.info("[map] zoom_out tooltip path ok")
                except Exception as z1:
                    logger.warning("[map] zoom_out tooltip path failed: %s — try alt", z1)
                    try:
                        zoom_out_alt = self._generator.page.locator("zoom-control m-button").first
                        await zoom_out_alt.wait_for(state="visible", timeout=_zoom_timeout_ms())
                        await zoom_out_alt.click()
                        await asyncio.sleep(0.5)
                        await zoom_out_alt.click()
                        await asyncio.sleep(0.5)
                        logger.info("[map] zoom_out alt path ok")
                    except Exception as z2:
                        logger.warning("[map] zoom_out skipped: %s", z2)

                logger.info("[map] step=take_screenshot -> %s", map_file)
                await self._generator.screenshot_handler.take_screenshot(self._generator.page, map_file)
                logger.info("[map] step=crop_image")
                self._generator.screenshot_handler.crop_image(map_file)
                logger.info("[map] done cadastral=%s file=%s", cadastral_number, map_file)
                return map_file
            except Exception as exc:
                last_error = exc
                logger.warning(
                    "[map] attempt failed cadastral=%s attempt=%s/3 reason=%s",
                    cadastral_number,
                    attempt,
                    exc,
                )
                if attempt < 3:
                    logger.info("[map] restart: close browser then retry cadastral=%s", cadastral_number)
                    try:
                        await self._generator.close()
                    except Exception:
                        pass
                    await asyncio.sleep(1)
                    continue
                logger.exception("[map] failed cadastral=%s after retries", cadastral_number)
                raise MapGeneratorError(f"Не удалось сгенерировать карту после 3 попыток: {exc}") from exc
        raise MapGeneratorError(f"Не удалось сгенерировать карту: {last_error}")

    async def generate_map_batch(self, land_plots: list[dict], output_dir: Optional[Path] = None) -> dict:
        results: dict = {}
        if self._generator._browser is None:
            logger.info("[map.batch] init browser once")
            await self._generator._init_browser()

        for plot in land_plots:
            cadastral_number = plot.get("cadastral_number")
            coordinates = plot.get("coordinates")
            if not cadastral_number:
                results[cadastral_number] = None
                continue
            try:
                logger.info("[map] batch item start cadastral=%s", cadastral_number)
                map_path = await self.generate_map(
                    cadastral_number=cadastral_number,
                    coordinates=coordinates,
                    output_dir=output_dir,
                )
                results[cadastral_number] = map_path
                await asyncio.sleep(1)
            except Exception as exc:
                logger.warning("[map] batch item failed cadastral=%s reason=%s", cadastral_number, exc)
                results[cadastral_number] = None
        return results
