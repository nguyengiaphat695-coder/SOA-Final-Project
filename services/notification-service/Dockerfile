FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY alembic.ini ./alembic.ini
COPY migrations ./migrations
# shared foundation (P6-01), provided by docker-compose additional_contexts: shared=./shared
COPY --from=shared bookstore_shared ./bookstore_shared

EXPOSE 8006

# 1) bring notification_db to the Alembic head, 2) start the API + SMTP worker.
CMD ["sh", "-c", "python -m app.migrate && exec uvicorn app.main:app --host 0.0.0.0 --port 8006 --no-access-log"]
