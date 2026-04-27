# Tenders Service (FastAPI)

Сервис парсинга тендеров: площадки (вкл/выкл, глубина в днях), минимальная сумма, regex- и LLM-фильтры, прогоны и планировщик. Управление из отдельного frontend через REST (см. прокси `frontend/app/api/tenders`).

## Запуск локально

Рабочая директория — корень `tenders_service`.

```powershell
cd tenders_service
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
playwright install chromium
copy .env.example .env
uvicorn app.main:app --reload --host 0.0.0.0 --port 8002
```

## Авторизация

HTTP: заголовок `X-API-Key` или `Authorization: Bearer <ключ>` (значение `SERVICE_API_KEY` в `.env`).

## Состояние прогона (админка / realtime)

- `GET /api/v1/realtime/parse-state` — JSON: активный `run_id`, флаг `parsing`, краткие поля текущего прогона (удобно для polling).
- `WebSocket /api/v1/realtime/parse-state/ws?api_key=<SERVICE_API_KEY>` — те же обновления раз в ~2.5 с, пока есть подписчики (браузер не шлёт заголовок `X-API-Key` в WS, поэтому ключ в query).

## Задачи и LLM

- **`GET/POST /api/v1/tasks`** — сохранённые задачи: имя, список кодов площадок, опционально `days_overrides` по коду. **`POST /api/v1/runs`** с телом `{ "task_id": <id> }` запускает прогон только по выбранным площадкам (в снимке они принудительно включены).
- **Ollama**: при непустом `OLLAMA_BASE_URL` в `.env` классификация LLM идёт в Ollama (`OLLAMA_MODEL`, по умолчанию `llama3.2`). Если URL пустой — используется ProxyAPI (`PROXYAPI_API_KEY`).

## Режимы прогона

- `parse_execution_mode=mock` (по умолчанию) — синтетические тендеры по **включённым** площадкам, без внешних сайтов.
- `parse_execution_mode=real` — сбор через реестр (`app/parsing/registry.py`) и Playwright. Площадка `demo` — демо-данные без сети. Остальные коды вызывают парсеры в `app/parsing/tenders_parser/` (см. `platform_fetchers.py`). Минимальная сумма подставляется в `tenders_parser.config` перед запуском. `KeywordFilter` внутри этих парсеров — заглушка (`check` всегда `True`): отбор по смыслу делает пайплайн сервиса (regex/LLM из БД).

## Переменные окружения

См. [.env.example](.env.example). Секреты LLM — только в `.env`, не через публичный API настроек.

## Предзаполнение БД (seed)

При старте [`init_db()`](app/db/init_db.py) в базу попадают **те же по смыслу** предопределённые данные, что в старом проекте частично жили в коде (`config`, списки regex, промпты). Исходники констант — в [`app/db/seed.py`](app/db/seed.py) и [`app/db/legacy_regex_seed.py`](app/db/legacy_regex_seed.py); после первой записи всё редактируется через API и хранится только в БД.

| Что | Таблица | Когда добавляется |
|-----|---------|-------------------|
| Значения настроек из `.env`/дефолтов | `app_settings` | для каждого ключа, если строки ещё нет |
| Список площадок (код, имя, `days_back`, выкл по умолчанию) | `platforms` | если таблица **пустая** |
| Три LLM-профиля (оценка / маркетинг / финмодели) | `llm_profiles` | если таблица **пустая** |
| Все legacy-regex (три категории × negative / high / positive) | `regex_filter_rules` | если таблица **пустая** |

Если нужно «переустановить заводские regex/площадки/профили», удалите соответствующие строки из БД (или файл `tenders.db`) и перезапустите сервис — seed сработает снова для **пустых** таблиц.

**Пока не вынесено в seed** (можно добавить позже): дополнительные слова positive/negative как в `FilterKeyword` старого проекта; дефолтные задания планировщика.

## Regex по трём категориям (как в TendersParser)

Логика совпадает с `keyword_filter.py` + `category_filter.py` из старого проекта:

| Категория (`category`) | Смысл |
|------------------------|--------|
| `valuation` | Оценка стоимости имущества |
| `market_research` | Маркетинговые исследования / анализ рынка |
| `business_finance` | Бизнес-планы и финансовое моделирование |

У каждой категории правила делятся на **`rule_kind`**:

- **`negative`** — срабатывает первым: совпадение ⇒ статус `no` (как чёрный список).
- **`high_confidence`** — если не отсеяли negative: совпадение ⇒ `yes` с высокой уверенностью.
- **`positive`** — подсчёт совпадений: 0 ⇒ `no`, 1 ⇒ `maybe` (идут в LLM), 2+ ⇒ `yes`.

На прогоне для каждого тендера считаются **три независимых** regex-статуса, затем LLM идёт **по приоритету**: сначала оценка, затем маркетинг (без уже принятых по `href`), затем бизнес-финансы.

**API:**

- `GET /api/v1/regex-filters` — все правила; query `?category=valuation` — только одна категория.
- `GET /api/v1/regex-filters/grouped` — три списка для админки.
- `POST /api/v1/regex-filters` / `PATCH` / `DELETE` — CRUD с полями `category`, `rule_kind`.
- `POST /api/v1/regex-filters/test` — тело `{ "text": "..." }` или с `"category": "valuation"` для одной категории.

При первом пустом БД подтягиваются **те же паттерны**, что были захардкожены в legacy (см. `app/db/legacy_regex_seed.py`).
