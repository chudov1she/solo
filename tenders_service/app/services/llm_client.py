"""Синхронный вызов LLM (батч): только Ollama Cloud."""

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


def _classify_ollama_cloud(
    names: list[str],
    system_prompt: str,
    *,
    api_key: str,
    model_name: str,
    base_url: str,
) -> list[dict[str, Any]]:
    if not api_key:
        return _fallback_yes(names, "no_ollama_cloud_key")

    tenders_block = "\n".join(f"ID {i}: {name}" for i, name in enumerate(names))
    user_prompt = f"Классифицируй следующие тендеры:\n\n{tenders_block}"
    full_prompt = f"{system_prompt}\n\n{user_prompt}"
    url = f"{base_url.rstrip('/')}/v1/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    payload = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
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
    choices = data.get("choices") or []
    if choices:
        content = ((choices[0].get("message") or {}).get("content") or "").strip()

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
    Используется только Ollama Cloud.
    """
    if not names:
        return []
    cloud_key = (settings.ollama_cloud_api_key or "").strip()
    cloud_model = (model or settings.ollama_cloud_model or "gemma4:31b-cloud").strip()
    cloud_base = (settings.ollama_cloud_base_url or "https://ollama.com").strip()
    return _classify_ollama_cloud(
        names,
        system_prompt,
        api_key=cloud_key,
        model_name=cloud_model,
        base_url=cloud_base,
    )
