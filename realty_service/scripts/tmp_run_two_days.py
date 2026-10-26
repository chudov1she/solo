"""Collect ads+torgi for explicit calendar days (MSK business days)."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import services.run_service as rs
import torgi_scraper as ts
from services.run_service import run_monitoring_job
from services.torgi_run_service import run_torgi_job

DAYS = ["2026-10-26", "2026-10-25"]  # yesterday + day-before for user (UTC+7 Oct 27)

_orig_ads = rs._fetch_and_filter_ads_by_category
_orig_torgi = ts.fetch_torgi_lots
_current_day: str | None = None


def _ads_patched(city_name, category_config, runtime_config):
    """Force date1/date2 to _current_day by temporarily wrapping settings path."""
    # Re-implement date injection: call original but with a fake runtime that
    # still has fetch_for_yesterday, then overwrite via monkeypatch of datetime.
    assert _current_day is not None
    day = datetime.strptime(_current_day, "%Y-%m-%d")

    class FakeDT:
        @classmethod
        def now(cls, tz=None):
            # original does: yesterday = now - 1 day
            # we want yesterday == _current_day => now == _current_day + 1 day
            base = day + timedelta(days=1)
            if tz is not None:
                from datetime import timezone
                if hasattr(tz, "key"):
                    return base.replace(tzinfo=tz)
                return base.replace(tzinfo=timezone.utc).astimezone(tz)
            return base

    saved = rs.datetime
    rs.datetime = FakeDT
    try:
        return _orig_ads(city_name, category_config, runtime_config)
    finally:
        rs.datetime = saved


def _torgi_patched(date_from=None, date_to=None, region_codes=None):
    assert _current_day is not None
    return _orig_torgi(date_from=_current_day, date_to=_current_day, region_codes=region_codes)


rs._fetch_and_filter_ads_by_category = _ads_patched
ts.fetch_torgi_lots = _torgi_patched

run_ids = []
for day in DAYS:
    _current_day = day
    print(f"\n===== START day={day} =====", flush=True)
    rid = run_monitoring_job()
    print(f"===== DONE day={day} run_id={rid} =====", flush=True)
    run_ids.append(rid)

print("ALL_DONE", run_ids, flush=True)
