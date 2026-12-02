FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app:/app/apps/analytics-api \
    DATA_DIR=/app/data \
    DUCKDB_MAX_MEMORY=8GB \
    DUCKDB_TEMP_DIR=/app/data/aggregated/_tmp_duckdb

COPY apps/analytics-api/requirements.txt /tmp/analytics-req.txt
COPY pipeline/requirements.txt /tmp/pipeline-req.txt
RUN pip install --no-cache-dir -r /tmp/analytics-req.txt -r /tmp/pipeline-req.txt

COPY pipeline /app/pipeline
COPY apps/analytics-api /app/apps/analytics-api

EXPOSE 8001
CMD ["uvicorn", "app.main:app", "--app-dir", "/app/apps/analytics-api", "--host", "0.0.0.0", "--port", "8001"]
