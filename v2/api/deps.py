from __future__ import annotations

from collections.abc import Callable

from v2.config import get_settings
from v2.services.r2.client import CloudflareR2Service, R2ServiceProtocol
from v2.workers.tasks import process_intake_job

_default_r2: CloudflareR2Service | None = None


async def get_r2_service() -> R2ServiceProtocol:
    global _default_r2
    if _default_r2 is None:
        s = get_settings()
        _default_r2 = CloudflareR2Service(
            account_id=s.r2_account_id,
            access_key_id=s.r2_access_key_id,
            secret_access_key=s.r2_secret_access_key,
            bucket_private=s.r2_bucket_private,
            bucket_public=s.r2_bucket_public,
            public_domain=s.r2_public_domain,
            endpoint_url=s.r2_endpoint_url,
        )
    return _default_r2


def _celery_enqueue_intake_job(job_id: str) -> None:
    process_intake_job.apply_async(args=[job_id], queue="q_intake_realtime")


async def get_intake_dispatcher() -> Callable[[str], None]:
    return _celery_enqueue_intake_job
