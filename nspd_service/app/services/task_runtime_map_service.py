from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from app.services.map_generator import close_map_generator, get_map_service
from app.services.task_runtime_types import RealEstateObject

logger = logging.getLogger(__name__)


class RuntimeMapService:
    def generate_maps(self, results: list[RealEstateObject], output_dir: Path) -> tuple[int, int]:
        return asyncio.run(self._generate_maps_async(results, output_dir))

    async def _generate_maps_async(self, results: list[RealEstateObject], output_dir: Path) -> tuple[int, int]:
        targets = [item for item in results if item.is_land_plot() and not item.has_error()]
        if not targets:
            return 0, 0

        output_dir.mkdir(parents=True, exist_ok=True)
        service = get_map_service()
        generated = 0
        missed = 0
        land_plots = [{"cadastral_number": item.cadastral_number, "coordinates": None} for item in targets]
        try:
            generated_map = await service.generate_map_batch(land_plots, output_dir=output_dir)
            for item in targets:
                path = generated_map.get(item.cadastral_number)
                if path:
                    item.map_image_path = str(path)
                    generated += 1
                else:
                    missed += 1
        except Exception as exc:
            logger.warning("Map batch generation failed: %s", exc)
            missed = len(targets)
        finally:
            try:
                await close_map_generator()
            except Exception:
                pass
        return generated, missed
