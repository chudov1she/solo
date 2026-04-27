from __future__ import annotations

import logging
import random
import asyncio
import json
from datetime import datetime
from pathlib import Path
from typing import Callable

import requests

from app.core.config import settings
from app.core import runtime as runtime_settings
from app.services.map_generator.click_handler import ClickHandler
from app.services.map_generator.data_extractor import MapDataExtractor
from app.services.map_generator.navigation import NavigationHandler
from app.services.map_generator import get_map_generator, close_map_generator
from app.services.task_runtime_types import RealEstateObject

logger = logging.getLogger(__name__)


def _lk_json_status_ok(payload: dict) -> bool:
    """ЛК/Росреестр часто отдаёт status как int 200 или строку \"200\"."""
    st = payload.get("status")
    if st is None:
        return False
    if isinstance(st, bool):
        return st is True
    try:
        return int(st) == 200
    except (TypeError, ValueError):
        return str(st).strip() == "200"


class RuntimeAPIError(Exception):
    pass


class RuntimeAPIClient:
    def __init__(self) -> None:
        self.api_key = settings.rosreestr_api_key
        self.timeout = max(runtime_settings.rosreestr_timeout_seconds(), 30)

    def is_configured(self) -> bool:
        if runtime_settings.api_simulation_mode():
            return True
        return bool(self.api_key)

    def check_availability(self) -> bool:
        if runtime_settings.api_simulation_mode():
            logger.info("[api] availability check skipped (simulation mode)")
            print("[API] availability check skipped: simulation mode is ON")
            return True
        if not self.api_key:
            logger.warning("[api] availability check failed: API key is missing")
            print("[API] availability check failed: ROSREESTR_API_KEY is missing")
            return False
        try:
            logger.info("[api] checking API availability via balance endpoint")
            print("[API] -> GET balance:", runtime_settings.rosreestr_lk_api_url(), {"type": "balance", "token": "***"})
            response = requests.get(
                runtime_settings.rosreestr_lk_api_url(),
                params={"type": "balance", "token": self.api_key},
                headers={"Token": self.api_key},
                timeout=self.timeout,
            )
            payload = response.json()
            logger.info("[api] availability response: http=%s status=%s", response.status_code, payload.get("status"))
            print("[API] <- balance response:", {"http": response.status_code, "status": payload.get("status"), "balance": payload.get("balance")})
            return _lk_json_status_ok(payload)
        except Exception as exc:
            logger.exception("[api] availability check exception: %s", exc)
            print("[API] availability check exception:", str(exc))
            return False

    def get_balance(self, *, ignore_simulation: bool = False) -> float | None:
        """Баланс ЛК (type=balance).

        По умолчанию в ``api_simulation_mode`` не ходит во внешний API (как и остальной клиент).
        С ``ignore_simulation=True`` — всегда запрос к ЛК при наличии ключа (эндпоинт /api-balance, виджет в UI).
        """
        if not ignore_simulation and runtime_settings.api_simulation_mode():
            return None
        if not self.api_key:
            return None
        try:
            response = requests.get(
                runtime_settings.rosreestr_lk_api_url(),
                params={"type": "balance", "token": self.api_key},
                headers={"Token": self.api_key},
                timeout=self.timeout,
            )
            if not response.ok:
                logger.warning(
                    "[api] balance http=%s text=%s",
                    response.status_code,
                    (response.text or "")[:500],
                )
                return None
            payload = response.json()
            if not _lk_json_status_ok(payload):
                logger.warning(
                    "[api] balance payload not ok: status=%s message=%s raw=%s",
                    payload.get("status"),
                    payload.get("message"),
                    str(payload)[:500],
                )
                return None
            balance = payload.get("balance")
            if balance is None and isinstance(payload.get("data"), dict):
                balance = (payload.get("data") or {}).get("balance")
            parsed = self._to_float(balance)
            if parsed is None:
                logger.warning("[api] balance missing or unparsable in payload keys=%s", list(payload.keys()))
            return parsed
        except Exception as exc:
            logger.warning("[api] balance request failed: %s", exc)
            return None

    def get_cadastral_data(self, cadastral_number: str) -> RealEstateObject:
        if runtime_settings.api_simulation_mode():
            logger.debug("[api] simulation request for %s", cadastral_number)
            print(f"[API] simulation request for cadastral={cadastral_number}")
            return self._simulate(cadastral_number)

        if not self.api_key:
            raise RuntimeAPIError("ROSREESTR_API_KEY is not configured")

        try:
            logger.info("[api] request cadastral=%s", cadastral_number)
            print("\n" + "=" * 80)
            print(f"[API] -> request cadastral={cadastral_number}")
            print("[API] endpoint:", runtime_settings.rosreestr_api_url())
            print("[API] params:", {"type": "object", "cadastr": cadastral_number, "token": "***"})
            response = requests.get(
                runtime_settings.rosreestr_api_url(),
                params={"type": "object", "cadastr": cadastral_number, "token": self.api_key},
                timeout=self.timeout,
                headers={"Token": self.api_key},
            )
            payload = response.json()
            logger.info(
                "[api] response cadastral=%s http=%s status=%s found=%s",
                cadastral_number,
                response.status_code,
                payload.get("status"),
                payload.get("found"),
            )
            inquiry_meta = payload.get("inquiry") or (payload.get("object") or {}).get("inquiry") or {}
            print(
                "[API] <- response meta:",
                {
                    "http": response.status_code,
                    "status": payload.get("status"),
                    "found": payload.get("found"),
                    "price": inquiry_meta.get("price"),
                    "balance": inquiry_meta.get("balance"),
                },
            )
            print("[API] <- response body:")
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            print("=" * 80 + "\n")
        except Exception as exc:
            raise RuntimeAPIError(f"API request failed: {exc}") from exc

        if not _lk_json_status_ok(payload):
            logger.warning(
                "[api] non-200 payload status for %s: message=%s",
                cadastral_number,
                payload.get("message"),
            )
            return RealEstateObject(
                cadastral_number=cadastral_number,
                error=payload.get("message") or "API error",
            )

        if not payload.get("found"):
            logger.warning("[api] object not found for %s", cadastral_number)
            map_data = asyncio.run(self._try_get_data_from_map(cadastral_number))
            if map_data:
                return map_data
            return RealEstateObject(cadastral_number=cadastral_number, error="Данные не найдены")

        obj = payload.get("object") or {}
        inquiry = payload.get("inquiry") or obj.get("inquiry") or {}
        return self._parse_response(
            cadastral_number,
            obj,
            inquiry.get("balance"),
            inquiry.get("price"),
        )

    def get_batch(
        self,
        cadastral_numbers: list[str],
        on_item: Callable[[RealEstateObject, int, int], None] | None = None,
    ) -> list[RealEstateObject]:
        logger.info("[api] batch started: total=%s", len(cadastral_numbers))
        print(f"[API] batch started: total={len(cadastral_numbers)}")
        out: list[RealEstateObject] = []
        total = len(cadastral_numbers)
        for idx, number in enumerate(cadastral_numbers, start=1):
            try:
                item = self.get_cadastral_data(number)
            except RuntimeAPIError as exc:
                logger.error("[api] request failed for %s: %s", number, exc)
                print(f"[API] request failed for cadastral={number}: {exc}")
                item = RealEstateObject(cadastral_number=number, error=str(exc))
            out.append(item)
            if on_item:
                try:
                    on_item(item, idx, total)
                except Exception:
                    pass
        logger.info("[api] batch finished")
        print("[API] batch finished")
        return out

    def _simulate(self, cadastral_number: str) -> RealEstateObject:
        last_digit = int(cadastral_number[-1]) if cadastral_number[-1].isdigit() else 0
        object_types = ["Земельный участок", "Здание", "Помещение", "Сооружение"]
        object_type = object_types[last_digit % len(object_types)]
        if "земель" in object_type.lower():
            return RealEstateObject(
                cadastral_number=cadastral_number,
                object_type=object_type,
                address="г. Санкт-Петербург, ул. Тестовая",
                area=round(random.uniform(500.0, 4000.0), 2),
                category="Земли населённых пунктов",
                permitted_use="Для размещения объектов жилой застройки",
                cadastral_value=round(random.uniform(1_000_000.0, 15_000_000.0), 2),
                rights="Право собственности",
                encumbrances=None,
                status="Актуально",
                api_balance=round(random.uniform(100.0, 10_000.0), 2),
            )
        return RealEstateObject(
            cadastral_number=cadastral_number,
            object_type=object_type,
            address="г. Санкт-Петербург, ул. Тестовая",
            area=round(random.uniform(20.0, 800.0), 2),
            permitted_use="Тестовое использование",
            cadastral_value=round(random.uniform(500_000.0, 8_000_000.0), 2),
            rights="Право собственности",
            encumbrances=None,
            status="Актуально",
            api_balance=round(random.uniform(100.0, 10_000.0), 2),
        )

    def _parse_response(
        self,
        cadastral_number: str,
        obj: dict,
        balance: float | None,
        price: float | None = None,
    ) -> RealEstateObject:
        address_obj = obj.get("address") or {}
        rights = self._join_rights(obj.get("rights") or [])
        encumbrances = self._join_encumbrances(obj.get("encumbrances") or [])
        area = self._to_float(obj.get("area"))
        if area is None:
            area = self._to_float((obj.get("mainCharacters") or {}).get("value"))

        status_code = obj.get("status")
        status_text = "Актуально" if status_code == "1" else "Не актуально" if status_code else None

        level = self._clean_nullable_string(obj.get("level"))
        purpose = self._clean_nullable_string(obj.get("purpose"))
        reg_date = obj.get("regDate") or None
        info_update_date = obj.get("infoUpdate") or None
        cad_cost_date = obj.get("cadCostDate") or None

        old_numbers_list = obj.get("oldNumbers", [])
        old_cadastral_number = None
        if isinstance(old_numbers_list, list):
            old_values: list[str] = []
            for old in old_numbers_list:
                if not isinstance(old, dict):
                    continue
                if old.get("numType") == "Кадастровый номер" and old.get("numValue") and old.get("numValue") != ".":
                    old_values.append(str(old.get("numValue")))
            if old_values:
                old_cadastral_number = "; ".join(old_values)

        coordinates = self._extract_coordinates(obj)
        category = self._clean_nullable_string((obj.get("land") or {}).get("landCategory"))
        response_cadastral_number = self._clean_nullable_string(obj.get("cadNumber")) or cadastral_number

        return RealEstateObject(
            cadastral_number=response_cadastral_number,
            object_type=obj.get("ObjectType"),
            address=address_obj.get("readableAddress"),
            area=area,
            category=category,
            permitted_use=self._first_permitted_use(obj.get("permittedUse") or []),
            cadastral_value=self._to_float(obj.get("cadCost")),
            rights=rights,
            encumbrances=encumbrances,
            status=status_text,
            level=level,
            purpose=purpose,
            reg_date=reg_date,
            info_update_date=info_update_date,
            old_cadastral_number=old_cadastral_number,
            cadastral_cost_date=cad_cost_date,
            date_assigned=reg_date,
            coordinates=coordinates,
            api_balance=self._to_float(balance),
            api_price=self._to_float(price),
        )

    async def _try_get_data_from_map(self, cadastral_number: str) -> RealEstateObject | None:
        try:
            logger.info("[map.api] _try_get_data_from_map start cadastral=%s", cadastral_number)
            map_generator = get_map_generator()
            if map_generator._browser is None:
                logger.info("[map.api] init browser")
                await map_generator._init_browser()
            page = map_generator._page
            if page is None:
                logger.warning("[map.api] page is None")
                return None
            navigation = NavigationHandler(page)
            click_handler = ClickHandler(page)
            data_extractor = MapDataExtractor(page)
            debug_dir = Path("storage/tasks/maps")
            debug_dir.mkdir(parents=True, exist_ok=True)
            debug_label = cadastral_number.replace(":", "_")
            logger.info("[map.api] step=open_map_page")
            await navigation.open_map_page(debug_dir=debug_dir, debug_label=debug_label)
            logger.info("[map.api] step=search")
            await navigation.search_cadastral_number(
                cadastral_number,
                debug_dir=debug_dir,
                debug_label=debug_label,
            )
            logger.info("[map.api] step=wait_search_results")
            await navigation.wait_for_search_results()
            logger.info("[map.api] step=click_cadastral")
            clicked = await click_handler.click_cadastral_button(cadastral_number)
            if not clicked:
                logger.warning("[map.api] click failed — no data")
                return None
            logger.info("[map.api] step=wait_map_load")
            await navigation.wait_for_map_load()
            await asyncio.sleep(2)
            logger.info("[map.api] step=extract_object_data")
            return await data_extractor.extract_object_data(cadastral_number)
        except Exception as exc:
            logger.warning("[map.api] _try_get_data_from_map failed: %s", exc)
            return None
        finally:
            try:
                await close_map_generator()
            except Exception:
                pass

    @staticmethod
    def _to_float(value: object) -> float | None:
        try:
            if value is None or value == "":
                return None
            return float(value)  # type: ignore[arg-type]
        except Exception:
            return None

    @staticmethod
    def _first_permitted_use(values: list[dict]) -> str | None:
        if not values:
            return None
        first = values[0] if isinstance(values[0], dict) else None
        if not first:
            return None
        return first.get("transcript")

    @staticmethod
    def _join_rights(values: list[dict]) -> str | None:
        parts: list[str] = []
        for item in values:
            if not isinstance(item, dict):
                continue
            right_type = item.get("rightTypeDesc")
            if not right_type:
                continue
            part = item.get("part")
            line_parts = [f"{right_type} ({part})" if part else right_type]
            if item.get("rightNumber"):
                line_parts.append(f"№ {item['rightNumber']}")
            if item.get("rightRegDate"):
                try:
                    line_parts.append(f"от {datetime.fromtimestamp(int(item['rightRegDate'])).strftime('%d.%m.%Y')}")
                except Exception:
                    pass
            parts.append("; ".join(line_parts))
        return "; ".join(parts) if parts else None

    @staticmethod
    def _join_encumbrances(values: list[dict]) -> str | None:
        parts: list[str] = []
        for item in values:
            if not isinstance(item, dict):
                continue
            enc_type = item.get("typeDesc")
            if not enc_type:
                continue
            line_parts = [enc_type]
            if item.get("rightNumber"):
                line_parts.append(f"№ {item['rightNumber']}")
            if item.get("startDate"):
                try:
                    line_parts.append(f"от {datetime.fromtimestamp(int(item['startDate'])).strftime('%d.%m.%Y')}")
                except Exception:
                    pass
            parts.append("; ".join(line_parts))
        return "; ".join(parts) if parts else None

    @staticmethod
    def _extract_coordinates(obj: dict) -> dict | None:
        object_type = str(obj.get("ObjectType") or "")
        if "земельный участок" not in object_type.lower():
            return None
        geometry = obj.get("geometry") or obj.get("coordinates")
        if isinstance(geometry, dict):
            center = geometry.get("centerPoint") or geometry.get("centroid")
            if isinstance(center, (list, tuple)) and len(center) >= 2:
                return {"x": float(center[0]), "y": float(center[1])}
            if isinstance(center, dict):
                x = center.get("x") or center.get("lon") or center.get("longitude")
                y = center.get("y") or center.get("lat") or center.get("latitude")
                if x is not None and y is not None:
                    return {"x": float(x), "y": float(y)}
        if isinstance(geometry, (list, tuple)) and len(geometry) >= 2:
            return {"x": float(geometry[0]), "y": float(geometry[1])}
        center_point = obj.get("centerPoint") or obj.get("centroid")
        if isinstance(center_point, (list, tuple)) and len(center_point) >= 2:
            return {"x": float(center_point[0]), "y": float(center_point[1])}
        if isinstance(center_point, dict):
            x = center_point.get("x") or center_point.get("lon") or center_point.get("longitude")
            y = center_point.get("y") or center_point.get("lat") or center_point.get("latitude")
            if x is not None and y is not None:
                return {"x": float(x), "y": float(y)}
        land_obj = obj.get("land", {})
        if isinstance(land_obj, dict):
            x = land_obj.get("x") or land_obj.get("lon") or land_obj.get("longitude")
            y = land_obj.get("y") or land_obj.get("lat") or land_obj.get("latitude")
            if x is not None and y is not None:
                return {"x": float(x), "y": float(y)}
        return None

    @staticmethod
    def _clean_nullable_string(value: object) -> str | None:
        if value is None:
            return None
        text = str(value).strip()
        if not text:
            return None
        if text.lower() == "null":
            return None
        return text
