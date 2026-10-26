"""Починка XLSX после openpyxl, чтобы Excel не показывал «восстановление»."""

from __future__ import annotations

import io
import re
import zipfile
from urllib.parse import quote, urlsplit, urlunsplit

_ILLEGAL_XML_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_FORMULA_PREFIXES = ("=", "+", "-", "@")


def sanitize_cell_text(value: object) -> object:
    """Убирает illegal XML и экранирует строки, которые Excel принимает за формулы."""
    if not isinstance(value, str):
        return value
    text = _ILLEGAL_XML_RE.sub("", value)
    # openpyxl/Excel: значение с '=' в начале уходит в <f>...</f> → recovery.
    if text.startswith(_FORMULA_PREFIXES):
        text = "'" + text
    return text


def safe_hyperlink_url(url: str) -> str:
    """
    Нормализует URL для OPC Relationship Target.
    Убирает angular-хвост torgi /(lotInfo:info) и percent-encode path/query.
    """
    raw = (url or "").strip()
    if not raw:
        return raw
    # Angular secondary route ломает OPC/Excel → recovery.
    raw = raw.replace("/(lotInfo:info)", "")
    parts = urlsplit(raw)
    path = quote(parts.path, safe="/")
    query = quote(parts.query, safe="=&%")
    fragment = quote(parts.fragment, safe="")
    return urlunsplit((parts.scheme, parts.netloc, path, query, fragment))


def fix_xlsx_package(data: bytes) -> bytes:
    """
    openpyxl 3.x пишет Target=\"/xl/worksheets/...\" (absolute) —
    Excel Desktop часто чинит файл с предупреждением.
    Переписываем на relative Target=\"worksheets/...\".
    """
    src = zipfile.ZipFile(io.BytesIO(data), "r")
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            payload = src.read(info.filename)
            if info.filename.endswith(".rels"):
                text = payload.decode("utf-8")
                text = text.replace('Target="/xl/', 'Target="')
                payload = text.encode("utf-8")
            # keep original compress type when possible
            dst.writestr(info, payload)
    src.close()
    return out.getvalue()
