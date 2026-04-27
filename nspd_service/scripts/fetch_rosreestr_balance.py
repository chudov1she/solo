#!/usr/bin/env python3
"""
Проверка ответа ЛК по балансу (type=balance), как в RuntimeAPIClient.

Запуск из корня сервиса:
  cd nspd_service
  python scripts/fetch_rosreestr_balance.py

Сырой HTTP выполняется всегда при наличии ROSREESTR_API_KEY в .env,
даже если в БД включена эмуляция API — чтобы увидеть реальный ответ провайдера.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import requests  # noqa: E402

from app.core import runtime as runtime_settings  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.services.task_runtime_api_service import (  # noqa: E402
    RuntimeAPIClient,
    _lk_json_status_ok,
)


def _mask(obj: object) -> object:
    if isinstance(obj, dict):
        out: dict[str, object] = {}
        for k, v in obj.items():
            lk = str(k).lower()
            if lk in ("token", "authorization", "api_key", "apikey"):
                out[k] = "***"
            else:
                out[k] = _mask(v)
        return out
    if isinstance(obj, list):
        return [_mask(x) for x in obj]
    return obj


def probe_raw(url: str, token: str | None, timeout: int) -> None:
    print("\n--- RAW HTTP (всегда при наличии ключа в .env) ---")
    if not token:
        print("ROSREESTR_API_KEY пуст — запрос к ЛК не отправляю.")
        return
    try:
        r = requests.get(
            url,
            params={"type": "balance", "token": token},
            headers={"Token": token},
            timeout=timeout,
        )
        print("http_status:", r.status_code, "ok:", r.ok)
        ct = (r.headers.get("content-type") or "").split(";")[0].strip()
        print("content-type:", ct or "(нет)")
        text = r.text or ""
        print("body_len:", len(text))
        snippet = text[:2500]
        if len(text) > 2500:
            snippet += "\n... [truncated]"
        print("body_snippet:\n", snippet)
        if "json" in ct.lower() or text.strip().startswith("{"):
            try:
                data = r.json()
                print("json_parsed (token masked):")
                print(json.dumps(_mask(data), ensure_ascii=False, indent=2))
                print("_lk_json_status_ok:", _lk_json_status_ok(data if isinstance(data, dict) else {}))
            except json.JSONDecodeError as e:
                print("json_parse_error:", e)
    except Exception as e:
        print("request_error:", repr(e))


def main() -> None:
    print("cwd:", os.getcwd())
    db = SessionLocal()
    try:
        runtime_settings.refresh_runtime_settings()
    finally:
        db.close()

    url = runtime_settings.rosreestr_lk_api_url()
    timeout = max(runtime_settings.rosreestr_timeout_seconds(), 30)
    sim = runtime_settings.api_simulation_mode()
    key = settings.rosreestr_api_key

    print("rosreestr_lk_api_url:", url)
    print("api_simulation_mode (из БД/рантайма):", sim)
    print("ROSREESTR_API_KEY задан:", bool(key))

    client = RuntimeAPIClient()
    print("\n--- RuntimeAPIClient.get_balance() (учитывает эмуляцию) ---")
    print("result:", client.get_balance())
    print("\n--- RuntimeAPIClient.get_balance(ignore_simulation=True) (как UI) ---")
    print("result:", client.get_balance(ignore_simulation=True))

    probe_raw(url, key, timeout)


if __name__ == "__main__":
    main()
