FROM python:3.12-slim
WORKDIR /app
COPY requirements-api.txt .
RUN pip install --no-cache-dir -r requirements-api.txt && useradd --uid 10001 --create-home assurance && mkdir -p /app/data && chown assurance /app/data
COPY api ./api
COPY web ./web
USER assurance
ENV CSV_DB_PATH=/app/data/assurance.sqlite3
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
