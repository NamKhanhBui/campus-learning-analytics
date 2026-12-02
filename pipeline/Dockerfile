FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    DATA_DIR=/app/data \
    DUCKDB_TEMP_DIR=/app/data/aggregated/_tmp_duckdb

COPY pipeline/requirements.txt /tmp/pipeline-req.txt
RUN pip install --no-cache-dir -r /tmp/pipeline-req.txt asyncpg>=0.30.0

COPY database /app/database
COPY pipeline /app/pipeline

CMD ["python", "-m", "pipeline.worker", "--interval", "15"]
