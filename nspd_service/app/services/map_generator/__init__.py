from app.services.map_generator.core import MapGenerator
from app.services.map_generator.exceptions import CadastralPlotNotFoundError, MapGeneratorError
from app.services.map_generator.generator import MapGeneratorService

_map_generator: MapGenerator | None = None
_map_service: MapGeneratorService | None = None


def get_map_generator() -> MapGenerator:
    global _map_generator
    if _map_generator is None:
        _map_generator = MapGenerator()
    return _map_generator


def get_map_service() -> MapGeneratorService:
    global _map_service, _map_generator
    if _map_service is None:
        if _map_generator is None:
            _map_generator = MapGenerator()
        _map_service = MapGeneratorService(_map_generator)
    return _map_service


async def close_map_generator() -> None:
    global _map_generator, _map_service
    if _map_generator:
        await _map_generator.close()
    _map_generator = None
    _map_service = None


__all__ = [
    "MapGenerator",
    "MapGeneratorService",
    "MapGeneratorError",
    "CadastralPlotNotFoundError",
    "get_map_generator",
    "get_map_service",
    "close_map_generator",
]
