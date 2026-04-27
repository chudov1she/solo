# syntax=docker/dockerfile:1
# Официальный образ уже содержит Chromium и системные зависимости —
# не запускаем `playwright install` при сборке (экономия ~15–35 мин на чистой машине).
# Версия образа и пакета playwright в requirements.txt должны совпадать.
FROM mcr.microsoft.com/playwright/python:v1.58.0-noble

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    xvfb \
    xauth \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

CMD ["sh", "-c", "xvfb-run -a -s \"-screen 0 1920x1080x24\" uvicorn app.main:app --host 0.0.0.0 --port 8000"]
