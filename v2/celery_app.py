from __future__ import annotations

from celery import Celery
from kombu import Exchange, Queue

from v2.config import get_settings

settings = get_settings()

celery_app = Celery(
    "olimpo_ingesta_v2",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["v2.workers.tasks"],
)

default_exchange = Exchange("olimpo_v2", type="direct")

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=50,
    task_queues=(
        Queue("q_intake_realtime", default_exchange, routing_key="q_intake_realtime"),
        Queue("q_labs_deferred", default_exchange, routing_key="q_labs_deferred"),
        Queue("q_dead_letter", default_exchange, routing_key="q_dead_letter"),
    ),
    task_default_queue="q_intake_realtime",
    task_routes={
        "v2.workers.tasks.process_intake_job": {"queue": "q_intake_realtime"},
        "v2.workers.tasks.dispatch_deferred_labs": {"queue": "q_labs_deferred"},
        "v2.workers.tasks.record_dead_letter": {"queue": "q_dead_letter"},
    },
)
