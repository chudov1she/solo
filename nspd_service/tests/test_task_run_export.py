"""Тесты полного Excel-экспорта прогона NSPD.

Запуск из каталога `nspd_service`:
  PYTHONPATH=. python3 -m unittest tests.test_task_run_export -v

Требуются зависимости из requirements.txt (openpyxl и др.).
"""
from __future__ import annotations

import unittest
from datetime import datetime, timezone
from types import SimpleNamespace


def _skip_if_no_export_deps() -> None:
    try:
        import openpyxl  # noqa: F401

        from app.services.task_run_export_service import build_run_export_xlsx  # noqa: F401
    except ImportError as exc:
        raise unittest.SkipTest(f"NSPD export deps missing: {exc}") from exc


class TestBuildRunExportXlsx(unittest.TestCase):
    def test_build_returns_xlsx_zip_signature(self) -> None:
        _skip_if_no_export_deps()
        from app.services.task_run_export_service import build_run_export_xlsx

        task = SimpleNamespace(
            id="T-export-unit",
            source="text",
            status="completed",
            stage="done",
            title="Задача тест экспорта",
            cadastral_numbers=["77:01:0001001:100"],
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
            created_by=None,
            processed_count=1,
            successful_count=1,
            failed_count=0,
            progress=100,
            has_partial_result=False,
            report_name=None,
            result_file_url=None,
            source_text=None,
            source_file_name=None,
            source_files=[],
            result_preview={
                "sheets": [
                    {
                        "name": "Результат",
                        "rows": [["Колонка А", "Колонка Б"], ["v1", "v2"]],
                    }
                ]
            },
            errors=[],
            logs=[],
        )
        raw, filename = build_run_export_xlsx(task)
        self.assertTrue(filename.endswith(".xlsx"))
        self.assertEqual(raw[:2], b"PK")

    def test_empty_preview_still_valid_xlsx(self) -> None:
        _skip_if_no_export_deps()
        from app.services.task_run_export_service import build_run_export_xlsx

        task = SimpleNamespace(
            id="T-export-empty",
            source="text",
            status="pending",
            stage="queued",
            title="Пустое превью",
            cadastral_numbers=[],
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
            created_by=None,
            processed_count=0,
            successful_count=0,
            failed_count=0,
            progress=0,
            has_partial_result=None,
            report_name=None,
            result_file_url=None,
            source_text=None,
            source_file_name=None,
            source_files=[],
            result_preview=None,
            errors=[],
            logs=[],
        )
        raw, _fn = build_run_export_xlsx(task)
        self.assertEqual(raw[:2], b"PK")


class TestExportFileEndpoint(unittest.TestCase):
    def test_export_requires_api_key(self) -> None:
        try:
            from fastapi.testclient import TestClient
        except ImportError as exc:
            raise unittest.SkipTest(f"fastapi not installed: {exc}") from exc

        from app.main import fastapi_app

        client = TestClient(fastapi_app)
        response = client.get("/api/v1/tasks/T-any/export-file")
        self.assertEqual(response.status_code, 401)

    def test_export_not_found_task(self) -> None:
        try:
            from fastapi.testclient import TestClient
        except ImportError as exc:
            raise unittest.SkipTest(f"fastapi not installed: {exc}") from exc

        from app.core.config import settings
        from app.main import fastapi_app

        client = TestClient(fastapi_app)
        response = client.get(
            "/api/v1/tasks/T-nonexistent-999999/export-file",
            headers={"X-API-Key": settings.service_api_key},
        )
        self.assertEqual(response.status_code, 404)
