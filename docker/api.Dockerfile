FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt uvicorn==0.34.3

COPY alembic.ini ./
COPY migrations ./migrations
COPY backend ./backend
COPY seed ./seed

RUN useradd --system app && mkdir -p /data/uploads && chown app /data/uploads
USER app

EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn backend.main:app --host 0.0.0.0 --port 8000"]
