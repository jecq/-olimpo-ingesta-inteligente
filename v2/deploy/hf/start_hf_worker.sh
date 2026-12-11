#!/bin/sh
set -eu

CONCURRENCY="${CELERY_CONCURRENCY:-2}"
QUEUES="${CELERY_QUEUES:-q_intake_realtime,q_labs_deferred,q_dead_letter}"
LOGLEVEL="${CELERY_LOGLEVEL:-INFO}"
MAX_TASKS="${CELERY_MAX_TASKS_PER_CHILD:-50}"
export PORT="${PORT:-7860}"

python -m v2.deploy.hf.health_server &
HEALTH_PID=$!

celery -A v2.celery_app:celery_app beat \
  -l "${LOGLEVEL}" \
  --schedule=/tmp/celerybeat-schedule &
BEAT_PID=$!

cleanup() {
  kill -TERM "${HEALTH_PID}" "${BEAT_PID}" 2>/dev/null || true
}
trap cleanup INT TERM EXIT

exec celery -A v2.celery_app:celery_app worker \
  -Q "${QUEUES}" \
  --concurrency="${CONCURRENCY}" \
  --max-tasks-per-child="${MAX_TASKS}" \
  --without-gossip \
  --without-mingle \
  --without-heartbeat \
  -l "${LOGLEVEL}"
