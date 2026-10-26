"""Состояние подписки proxy.market — информблок для письма.

Источник данных — API proxy.market:
    GET {base}/balance/{api_key}                     -> {"balance": "0.00"}
    GET {base}/v2/packages/{api_key}?page=1&perPage=50
                                                     -> {"data":[{total,used,expires_at,...}]}

Важно: api.dashboard.proxy.market недоступен напрямую с датацентровых IP
(тот же фильтр, что и у torgi.gov.ru), поэтому запрос идёт через сам
резидентный прокси (PROXYMARKET_URL).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from html import escape

import requests

from settings import get_settings

MSK = timezone(timedelta(hours=3))

_GB = 1024 ** 3

_RETRIES = 5
_RETRY_DELAY = 5
# Пауза перед КАЖДЫМ запросом к API: резидентный пул не любит очередь из
# нескольких запросов подряд (balance + packages) и отдаёт 503.
_REQUEST_GAP = 2


def _fmt_gb(value: float) -> str:
    gb = value / _GB
    if gb >= 10:
        return f"{gb:.1f} ГБ"
    if gb >= 0.1:
        return f"{gb:.2f} ГБ"
    return f"{gb * 1024:.0f} МБ"


def _fmt_rub(raw) -> str:
    try:
        return f"{float(raw):.2f} \u20bd"
    except (TypeError, ValueError):
        return f"{raw} \u20bd"


def _get_json(url: str, params: dict | None, proxies, timeout: int) -> dict:
    """GET с ретраями: резидентный пул иногда отвечает 503 No exit node."""
    import time as _time

    last_exc: Exception | None = None
    for attempt in range(1, _RETRIES + 1):
        # пауза перед каждым обращением — пул должен «остыть» между запросами
        _time.sleep(_REQUEST_GAP)
        try:
            resp = requests.get(url, params=params, proxies=proxies, timeout=timeout)
            resp.raise_for_status()
            return resp.json()
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            if attempt < _RETRIES:
                _time.sleep(_RETRY_DELAY)
    raise RuntimeError(str(last_exc))


def fetch_proxymarket_stats() -> dict | None:
    """Возвращает dict со состоянием подписки или None, если данных нет."""
    settings = get_settings()
    key = (settings.proxymarket_api_key or "").strip()
    if not key:
        print("proxy.market stats: PROXYMARKET_API_KEY не задан — блок пропущен")
        return None

    base = (settings.proxymarket_api_base_url or "").rstrip("/")
    timeout = settings.proxymarket_api_timeout_seconds
    proxies = None
    if settings.proxymarket_url:
        proxies = {"http": settings.proxymarket_url, "https": settings.proxymarket_url}

    try:
        balance_raw = _get_json(
            f"{base}/balance/{key}", None, proxies, timeout
        ).get("balance")
        packages = _get_json(
            f"{base}/v2/packages/{key}",
            {"page": 1, "perPage": 50},
            proxies,
            timeout,
        ).get("data") or []
    except Exception as exc:  # noqa: BLE001 — не роняем прогон из-за статистики
        print(f"proxy.market stats fetch failed: {exc}")
        return None

    active = [p for p in packages if p.get("is_active") and p.get("prepaid")]
    total = sum(int(p.get("total") or 0) for p in active)
    used = sum(int(p.get("used") or 0) for p in active)
    remaining = max(total - used, 0)

    expires_ts: int | None = None
    for p in active:
        ts = p.get("expires_at")
        if ts and (expires_ts is None or ts < expires_ts):
            expires_ts = ts
    expires_at = (
        datetime.fromtimestamp(expires_ts, tz=MSK) if expires_ts else None
    )

    days_left = None
    if expires_at:
        days_left = (expires_at - datetime.now(tz=MSK)).days

    try:
        balance = float(balance_raw)
    except (TypeError, ValueError):
        balance = None

    return {
        "balance": balance,
        "balance_raw": balance_raw,
        "total": total,
        "used": used,
        "remaining": remaining,
        "expires_at": expires_at,
        "days_left": days_left,
        "packages": len(active),
        "name": ", ".join(sorted({str(p.get("name") or "") for p in active})) or "—",
    }


def build_proxymarket_block() -> str:
    """HTML-блок «состояние прокси» для вставки в письмо. "" — если данных нет."""
    stats = fetch_proxymarket_stats()
    if not stats:
        return ""

    used_pct = 0.0
    if stats["total"]:
        used_pct = max(0.0, min(100.0, 100.0 * stats["used"] / stats["total"]))

    balance_txt = (
        _fmt_rub(stats["balance_raw"]) if stats["balance_raw"] is not None else "—"
    )

    if stats["remaining"] <= 0:
        traffic_color = "#b91c1c"
    elif stats["remaining"] < _GB // 4:
        traffic_color = "#b45309"
    else:
        traffic_color = "#166534"

    if stats["expires_at"]:
        expires_txt = stats["expires_at"].strftime("%d.%m.%Y, %H:%M (МСК)")
        d = stats["days_left"]
        if d is None:
            days_txt = ""
        elif d < 0:
            days_txt = "срок истёк"
        elif d == 0:
            days_txt = "истекает сегодня"
        else:
            days_txt = f"осталось {d} дн."
        expiry_color = "#b45309" if (d is not None and d <= 7) else "#1f2937"
    else:
        expires_txt = "—"
        days_txt = ""
        expiry_color = "#1f2937"

    packages_note = (
        f" (пакетов: {stats['packages']})" if stats["packages"] > 1 else ""
    )

    return f"""
<div style="border:1px solid #e2e8f0;background:#f8fafc;border-radius:10px;padding:14px 16px;margin:12px 0;">
  <div style="font-size:14px;font-weight:700;color:#0f172a;margin-bottom:10px;">
    Прокси-сервис proxy.market — состояние подписки
  </div>
  <table role="presentation" cellpadding="0" cellspacing="0" style="border-collapse:collapse;width:100%;font-size:13px;color:#1f2937;">
    <tr>
      <td style="padding:7px 10px;border-bottom:1px solid #e2e8f0;color:#64748b;width:42%;">Баланс</td>
      <td style="padding:7px 10px;border-bottom:1px solid #e2e8f0;font-weight:700;">{escape(balance_txt)}</td>
    </tr>
    <tr>
      <td style="padding:7px 10px;border-bottom:1px solid #e2e8f0;color:#64748b;">Остаток трафика</td>
      <td style="padding:7px 10px;border-bottom:1px solid #e2e8f0;font-weight:700;color:{traffic_color};">
        {escape(_fmt_gb(stats["remaining"]))}
        <span style="color:#64748b;font-weight:400;">из {escape(_fmt_gb(stats["total"]))}{escape(packages_note)}</span>
      </td>
    </tr>
    <tr>
      <td style="padding:7px 10px;border-bottom:1px solid #e2e8f0;color:#64748b;">Пакет действует до</td>
      <td style="padding:7px 10px;border-bottom:1px solid #e2e8f0;font-weight:700;color:{expiry_color};">
        {escape(expires_txt)} <span style="color:#64748b;font-weight:400;">{escape(days_txt)}</span>
      </td>
    </tr>
    <tr>
      <td colspan="2" style="padding:10px 10px 2px 10px;">
        <div style="background:#e2e8f0;border-radius:999px;height:8px;width:100%;">
          <div style="background:{traffic_color};border-radius:999px;height:8px;width:{used_pct:.2f}%;"></div>
        </div>
        <div style="font-size:12px;color:#64748b;margin-top:6px;">
          Израсходовано {escape(_fmt_gb(stats["used"]))} ({used_pct:.1f}%)
        </div>
      </td>
    </tr>
  </table>
</div>
"""
