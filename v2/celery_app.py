from __future__ import annotations

import ssl
from typing import Any

from celery import Celery
from kombu import Exchange, Queue

from v2.config import get_settings

_CERT_REQS_MAP: dict[str, int] = {
    "CERT_REQUIRED": ssl.CERT_REQUIRED,
    "CERT_OPTIONAL": ssl.CERT_OPTIONAL,
    "CERT_NONE": ssl.CERT_NONE,
}


def build_redis_ssl_options(
    redis_url: str,
    cert_reqs_name: str = "CERT_REQUIRED",
) -> dict[str, Any] | None:
    """Construye opciones TLS para Celery cuando el broker/backend usa rediss://."""
    if not (redis_url or "").strip().lower().startswith("rediss://"):
        return None
    normalized = (cert_reqs_name or "CERT_REQUIRED").strip().upper()
    if normalized not in _CERT_REQS_MAP:
        raise ValueError(
            f"REDIS_TLS_CERT_REQS inválido: {cert_reqs_name}. "
            f"Usa uno de: {', '.join(_CERT_REQS_MAP)}"
        )
    return {"ssl_cert_reqs": _CERT_REQS_MAP[normalized]}


def configure_redis_tls(
    app: Celery,
    redis_url: str,
    cert_reqs_name: str = "CERT_REQUIRED",
) -> dict[str, Any] | None:
    """Aplica configuración TLS de broker/backend si redis_url usa rediss://."""
    ssl_opts = build_redis_ssl_options(redis_url, cert_reqs_name)
    if ssl_opts is not None:
        app.conf.update(
            broker_use_ssl=ssl_opts,
            redis_backend_use_ssl=ssl_opts,
        )
    return ssl_opts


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
    worker_enable_remote_control=False,
    broker_transport_options={"visibility_timeout": 10800},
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

configure_redis_tls(celery_app, settings.redis_url, settings.redis_tls_cert_reqs)
