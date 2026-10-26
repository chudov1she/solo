FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Российские корневые сертификаты (torgi.gov.ru подписан Russian Trusted Root CA)
COPY certs/russian_root_ca.pem /usr/local/share/ca-certificates/russian_root_ca.pem
COPY certs/russian_sub_ca.pem /usr/local/share/ca-certificates/russian_sub_ca.pem

COPY src/ .

VOLUME ["/app/data", "/app/reports"]

CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]