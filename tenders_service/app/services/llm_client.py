"""Синхронный вызов LLM (батч): Ollama (основной) или ProxyAPI."""

from __future__ import annotations

import json
import logging
import random
import time
from typing import Any

import requests

from app.core.config import settings

logger = logging.getLogger(__name__)


def _fallback_yes(names: list[str], reason: str) -> list[dict[str, Any]]:
    return [{"result": True, "confidence": 0.5, "reason": reason} for _ in names]


def _classify_ollama(names: list[str], system_prompt: str, *, model: str | None) -> list[dict[str, Any]]:
    base = (settings.ollama_base_url or "").strip().rstrip("/")
    m = (model or settings.ollama_model or "llama3.2").strip()
    if not base:
        return _fallback_yes(names, "ollama_base_url_empty")

    tenders_block = "\n".join(f"ID {i}: {name}" for i, name in enumerate(names))
    user_prompt = f"Классифицируй следующие тендеры:\n\n{tenders_block}"
    full_prompt = f"{system_prompt}\n\n{user_prompt}"
    url = f"{base}/api/chat"
    payload = {
        "model": m,
        "messages": [{"role": "user", "content": full_prompt}],
        "stream": False,
        "options": {"temperature": 0.2},
        "format": "json",
    }

    try:
        response = requests.post(url, json=payload, timeout=120)
    except requests.RequestException as exc:
        logger.error("Ollama network: %s", exc)
        return _fallback_yes(names, "ollama_network_error")

    if response.status_code != 200:
        logger.error("Ollama error %s: %s", response.status_code, response.text[:500])
        return _fallback_yes(names, f"ollama_{response.status_code}")

    try:
        data = response.json()
    except Exception:
        return _fallback_yes(names, "ollama_bad_json")

    content = (data.get("message") or {}).get("content") or ""
    if isinstance(content, dict):
        content = json.dumps(content, ensure_ascii=False)
    content = str(content).strip()
    if not content:
        return _fallback_yes(names, "ollama_empty_response")

    if content.startswith("```"):
        parts = content.split("```")
        content = parts[1] if len(parts) > 1 else content
        if content.startswith("json"):
            content = content[4:]
        content = content.strip()

    try:
        parsed = json.loads(content)
        results_map = {int(item["id"]): item for item in parsed.get("results", []) if "id" in item}
    except (json.JSONDecodeError, TypeError, ValueError):
        return _fallback_yes(names, "ollama_parse_json_error")

    out: list[dict[str, Any]] = []
    for i in range(len(names)):
        res = results_map.get(i)
        if res:
            out.append(
                {
                    "result": bool(res.get("result", False)),
                    "confidence": float(res.get("confidence", 0.5)),
                    "reason": str(res.get("reason", "")),
                }
            )
        else:
            out.append({"result": True, "confidence": 0.5, "reason": "missing_in_response"})
    return out


def _classify_proxyapi(names: list[str], system_prompt: str, *, model: str | None) -> list[dict[str, Any]]:
    api_key = (settings.proxyapi_api_key or "").strip()
    m = (model or settings.proxyapi_model or "gemini-2.0-flash-lite").strip()
    if not api_key:
        return _fallback_yes(names, "no_proxyapi_key")

    tenders_block = "\n".join(f"ID {i}: {name}" for i, name in enumerate(names))
    user_prompt = f"Классифицируй следующие тендеры:\n\n{tenders_block}"
    full_prompt = f"{system_prompt}\n\n{user_prompt}"
    url = f"https://api.proxyapi.ru/google/v1beta/models/{m}:generateContent"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    payload = {
        "contents": [{"parts": [{"text": full_prompt}]}],
        "generationConfig": {
            "temperature": 0.2,
            "maxOutputTokens": 4000,
            "responseMimeType": "application/json",
        },
    }

    max_retries = 5
    base_delay = 5.0
    response = None
    for attempt in range(max_retries):
        try:
            response = requests.post(url, headers=headers, json=payload, timeout=90)
            if response.status_code == 200:
                break
            if response.status_code == 429:
                delay = base_delay * (2**attempt) + random.uniform(1, 3)
                logger.warning("LLM 429, retry in %.1fs", delay)
                time.sleep(delay)
                continue
            if response.status_code >= 500:
                logger.warning("LLM %s, retry", response.status_code)
                time.sleep(5)
                continue
            logger.error("LLM error %s: %s", response.status_code, response.text[:500])
            return _fallback_yes(names, f"api_{response.status_code}")
        except requests.RequestException as exc:
            logger.error("LLM network: %s", exc)
            if attempt < max_retries - 1:
                time.sleep(5)
                continue
            return _fallback_yes(names, "network_error")
    else:
        return _fallback_yes(names, "max_retries")

    try:
        data = response.json()
    except Exception:
        return _fallback_yes(names, "bad_json")

    content = ""
    candidates = data.get("candidates") or []
    if candidates:
        parts = (candidates[0].get("content") or {}).get("parts") or []
        if parts and "text" in parts[0]:
            content = parts[0]["text"] or ""

    if not content:
        return _fallback_yes(names, "empty_response")

    if content.startswith("```"):
        parts = content.split("```")
        content = parts[1] if len(parts) > 1 else content
        if content.startswith("json"):
            content = content[4:]
        content = content.strip()

    try:
        parsed = json.loads(content)
        results_map = {int(item["id"]): item for item in parsed.get("results", []) if "id" in item}
    except (json.JSONDecodeError, TypeError, ValueError):
        return _fallback_yes(names, "json_error")

    out: list[dict[str, Any]] = []
    for i in range(len(names)):
        res = results_map.get(i)
        if res:
            out.append(
                {
                    "result": bool(res.get("result", False)),
                    "confidence": float(res.get("confidence", 0.5)),
                    "reason": str(res.get("reason", "")),
                }
            )
        else:
            out.append({"result": True, "confidence": 0.5, "reason": "missing_in_response"})
    return out


def classify_batch(names: list[str], system_prompt: str, *, model: str | None = None) -> list[dict[str, Any]]:
    """
    Возвращает по одному dict на элемент names: result, confidence, reason.
    При непустом OLLAMA_BASE_URL — только Ollama; иначе ProxyAPI (если задан ключ).
    """
    if not names:
        return []
    if (settings.ollama_base_url or "").strip():
        return _classify_ollama(names, system_prompt, model=model)
    return _classify_proxyapi(names, system_prompt, model=model)
