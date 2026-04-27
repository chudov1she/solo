from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from PIL import Image, ImageOps

logger = logging.getLogger(__name__)


class ScreenshotHandler:
    def prepare_output_dir(self, output_dir: Optional[Path] = None) -> Path:
        target = Path(output_dir) if output_dir else Path("storage/tasks/maps")
        target.mkdir(parents=True, exist_ok=True)
        return target

    def get_map_file_path(self, output_dir: Path, cadastral_number: str) -> Path:
        safe = cadastral_number.replace(":", "_")
        return output_dir / f"{safe}_map.png"

    async def take_screenshot(self, page, map_file: Path) -> None:
        logger.info("[map.shot] screenshot full_page=false path=%s", map_file)
        await page.screenshot(path=str(map_file), full_page=False)
        logger.info("[map.shot] screenshot bytes written")

    def crop_image(self, map_file: Path) -> None:
        try:
            logger.info("[map.shot] crop border=(550,120,150,180) path=%s", map_file)
            img = Image.open(map_file)
            border = (550, 120, 150, 180)
            cropped = ImageOps.crop(img, border)
            cropped.save(map_file)
            logger.info("[map.shot] crop done")
        except Exception as exc:
            logger.warning("[map.shot] crop skipped: %s", exc)
            return
