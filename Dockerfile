FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY pamirgo ./pamirgo

# Без DATABASE_URL база SQLite хранится в /app/data (подключите сюда постоянный диск).
VOLUME ["/app/data"]
EXPOSE 8080
CMD ["python", "-m", "pamirgo"]
