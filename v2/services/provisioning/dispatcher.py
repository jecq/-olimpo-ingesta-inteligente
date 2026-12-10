from __future__ import annotations

import hashlib
import hmac
import json
import time
from collections.abc import Callable
from typing import Any

import httpx
from sqlalchemy.orm import Session

from v2.models.entities import ProvisioningEvent, utc_now


def sign_provision_envelope(envelope: dict[str, Any], secret: str) -> str:
    """Firma determinística HMAC-SHA256 (`sha256=<hex>`) sobre JSON canónico."""
    canonical = json.dumps(envelope, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    digest = hmac.new(
        secret.encode("utf-8"),
        canonical.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"sha256={digest}"


class ProvisioningDispatcher:
    """Cliente HTTP firmado hacia los SaaS verticales `Opti[NN]` con reintentos exponenciales y DLQ."""

    def __init__(
        self,
        *,
        hmac_secret: str,
        transport: httpx.BaseTransport | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
        max_attempts: int = 3,
        timeout_seconds: float = 5.0,
    ) -> None:
        self.hmac_secret = hmac_secret
        self.transport = transport
        self.sleep_fn = sleep_fn
        self.max_attempts = max(1, int(max_attempts))
        self.timeout_seconds = timeout_seconds

    def dispatch(
        self,
        event_row: ProvisioningEvent,
        target_webhook_url: str | None,
        db: Session,
        *,
        dlq_callback: Callable[[str, str], Any] | None = None,
    ) -> ProvisioningEvent:
        if not target_webhook_url:
            event_row.delivery_status = "PENDING"
            event_row.updated_at_utc = utc_now()
            db.add(event_row)
            db.commit()
            return event_row

        signature = sign_provision_envelope(
            event_row.envelope_payload_json,
            self.hmac_secret or "dev-placeholder-hmac",
        )
        headers = {
            "X-Olimpo-Signature": signature,
            "X-Idempotency-Key": event_row.idempotency_key,
            "Content-Type": "application/json",
        }
        body_bytes = json.dumps(
            event_row.envelope_payload_json,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")

        last_err: str | None = None
        last_status: int | None = None

        with httpx.Client(transport=self.transport, timeout=self.timeout_seconds) as client:
            for attempt in range(1, self.max_attempts + 1):
                event_row.attempts = attempt
                try:
                    resp = client.post(target_webhook_url, content=body_bytes, headers=headers)
                    last_status = resp.status_code
                    if 200 <= resp.status_code < 300:
                        external_id: str | None = None
                        try:
                            data = resp.json()
                            if isinstance(data, dict):
                                external_id = (
                                    data.get("external_tenant_id")
                                    or data.get("tenant_id")
                                )
                        except ValueError:
                            external_id = None

                        event_row.delivery_status = "DELIVERED"
                        event_row.http_status_code = resp.status_code
                        event_row.external_tenant_id = external_id
                        event_row.last_error = None
                        event_row.updated_at_utc = utc_now()
                        db.add(event_row)
                        db.commit()
                        return event_row

                    last_err = f"HTTP {resp.status_code}: {resp.text[:240]}"
                except httpx.HTTPError as exc:
                    last_err = f"HTTPError: {exc}"

                event_row.delivery_status = "RETRYING" if attempt < self.max_attempts else "DEAD_LETTER"
                event_row.http_status_code = last_status
                event_row.last_error = last_err
                event_row.updated_at_utc = utc_now()
                db.add(event_row)
                db.commit()

                if attempt < self.max_attempts:
                    self.sleep_fn(0.1 * (2 ** (attempt - 1)))

        event_row.delivery_status = "DEAD_LETTER"
        event_row.updated_at_utc = utc_now()
        db.add(event_row)
        db.commit()

        if dlq_callback is not None:
            dlq_callback(event_row.job_id, last_err or "Provisioning HTTP exhausted retries")
        return event_row
