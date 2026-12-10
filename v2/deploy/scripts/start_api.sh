#!/bin/sh
set -eu

if [ "${RUN_MIGRATIONS_ON_START:-false}" = "true" ] || [ "${RUN_MIGRATIONS_ON_START:-false}" = "1" ]; then
  echo "[olimpo-v2-api] Executing alembic upgrade head..."
  (cd /app/v2 && alembic upgrade head)
fi

PORT_VALUE="${PORT:-8000}"
WORKERS_VALUE="${WEB_CONCURRENCY:-1}"

exec uvicorn v2.main:app \
  --host 0.0.0.0 \
  --port "${PORT_VALUE}" \
  --workers "${WORKERS_VALUE}" \
  --proxy-headers \
  --forwarded-allow-ips="*"
