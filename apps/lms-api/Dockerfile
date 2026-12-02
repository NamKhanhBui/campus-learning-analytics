FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app:/app/apps/lms-api

COPY apps/lms-api/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

COPY database /app/database
COPY apps/lms-api /app/apps/lms-api

EXPOSE 8000
CMD ["sh", "-c", "python -m database.migrations.run_migrations && python -m database.seeds.seed_lms_data && exec uvicorn app.main:app --app-dir /app/apps/lms-api --host 0.0.0.0 --port 8000"]
