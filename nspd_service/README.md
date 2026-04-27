# NSPD Service (FastAPI)

Сервис выполнения задач NSPD: parsing, API lookup, map generation (Playwright), Excel generation, object storage, downloads и realtime updates (WS + Socket.IO).

## Запуск локально

Рабочая директория — корень `nspd_service` (рядом с `app/`, `requirements.txt`).

### 1. Виртуальное окружение (venv)

**Windows (PowerShell):**

```powershell
cd nspd_service
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

**macOS / Linux:**

```bash
cd nspd_service
python3 -m venv venv
source venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Каталог `venv/` в git не коммитится (см. `.gitignore`).

### 2. Конфигурация

Скопируйте `.env.example` в `.env` и при необходимости поправьте значения (в первую очередь `SERVICE_API_KEY`).

### 3. Браузер для карт (Playwright)

Генерация карт использует Chromium. После установки пакетов один раз:

```bash
playwright install chromium
```

(В активированном venv команда `playwright` доступна из `PATH`.)

### 4. Сервер

С активированным venv:

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Без активации venv на Windows можно так:

```powershell
.\venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

## Авторизация

- Для HTTP-роутов задач и настроек нужен `X-API-Key` (или `Authorization: Bearer <api-key>`).
- Realtime работает по short-lived token:
  - получить токен: `GET /api/v1/tasks/realtime-auth` (тоже под API key),
  - подключиться к `ws/tasks?token=<token>` или Socket.IO `auth.token=<token>`.

## Настройки через API

Параметры выполнения (режим задач, флаги API, таймауты, объектное хранилище без секретов, ключевые таймауты Playwright/карты) можно **читать и менять в SQLite** без правки `.env`:

- `GET /api/v1/settings` — эффективные значения и список `keys_overridden_from_database`.
- `PATCH /api/v1/settings` — частичное обновление; передайте `null` по полю, чтобы удалить переопределение и вернуться к значению из окружения **на момент старта процесса** (переменные из `.env` перечитываются при рестарте `uvicorn`).

Секреты (`SERVICE_API_KEY`, `ROSREESTR_API_KEY`, ключи S3) по-прежнему только в `.env`.

## Режим выполнения задач

- `TASK_EXECUTION_MODE=emulated` — эмуляция этапов.
- `TASK_EXECUTION_MODE=real` — полный pipeline.
- `API_SIMULATION_MODE=true` — симуляция внешнего API.
- `USE_MAP_GENERATION=true` — включить генерацию карт.

## Документация и health

- Swagger UI: `http://127.0.0.1:8000/docs` (описания API и схем на русском)
- OpenAPI JSON: `http://127.0.0.1:8000/openapi.json`
- Healthcheck: `GET /api/v1/health/ping`

После старта `uvicorn` в другом терминале:

```powershell
Invoke-WebRequest -Uri http://127.0.0.1:8000/api/v1/health/ping -UseBasicParsing | Select-Object StatusCode, Content
```

Ожидаемо: статус `200`, тело `{"message":"pong"}`.
