#!/bin/sh
set -eu

MODE="${WORKER_MODE:-worker}"
CONCURRENCY="${CELERY_CONCURRENCY:-2}"
QUEUES="${CELERY_QUEUES:-q_intake_realtime,q_labs_deferred,q_dead_letter}"
LOGLEVEL="${CELERY_LOGLEVEL:-INFO}"
MAX_TASKS="${CELERY_MAX_TASKS_PER_CHILD:-50}"

if [ "${MODE}" = "beat" ]; then
  exec celery -A v2.celery_app:celery_app beat \
    -l "${LOGLEVEL}" \
    --schedule=/tmp/celerybeat-schedule
elif [ "${MODE}" = "worker" ]; then
  exec celery -A v2.celery_app:celery_app worker \
    -Q "${QUEUES}" \
    --concurrency="${CONCURRENCY}" \
    --max-tasks-per-child="${MAX_TASKS}" \
    --without-gossip \
    --without-mingle \
    --without-heartbeat \
    -l "${LOGLEVEL}"
else
  echo "[olimpo-v2-worker] Unsupported WORKER_MODE: ${MODE} (expected 'worker' or 'beat')" >&2
  exit 1
fi
