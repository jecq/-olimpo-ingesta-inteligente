from __future__ import annotations

import hashlib
import hmac
import json
import logging
import random
import re
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from v2.celery_app import celery_app
from v2.config import SettingsV2, get_settings
from v2.db.session import make_session_factory
from v2.models.deduplication import (
    normalize_business_name,
    normalize_e164,
    seed_default_verticals,
    upsert_or_merge_merchant,
)
from v2.models.entities import IngestionJob, VerticalRegistry, utc_now
from v2.services.r2.client import CloudflareR2Service, R2ServiceProtocol
from v2.workers.extractor import GeminiExtractorProtocol, GeminiV2Extractor
from v2.workers.vision import process_adaptive_asset

logger = logging.getLogger(__name__)


def _build_slug(business_name: str, card_id: str) -> str:
    norm = normalize_business_name(business_name)
    dashed = re.sub(r"\s+", "-", norm).strip("-")
    suffix = re.sub(r"[^a-z0-9]", "", card_id.lower())[:6] or "000001"
    combined = f"{dashed}-{suffix}" if dashed else f"comercio-{suffix}"
    combined = re.sub(r"-{2,}", "-", combined)[:80].strip("-")
    if len(combined) < 3:
        combined = f"card-{suffix}"
    return combined


def sign_provision_envelope(envelope: dict[str, Any], secret: str) -> str:
    """Genera firma determinística `sha256=<hex>` sobre el JSON canónico del sobre."""
    canonical = json.dumps(envelope, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    digest = hmac.new(
        secret.encode("utf-8"),
        canonical.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"sha256={digest}"


def _build_r2_from_settings(settings: SettingsV2) -> CloudflareR2Service:
    return CloudflareR2Service(
        account_id=settings.r2_account_id,
        access_key_id=settings.r2_access_key_id,
        secret_access_key=settings.r2_secret_access_key,
        bucket_private=settings.r2_bucket_private,
        bucket_public=settings.r2_bucket_public,
        public_domain=settings.r2_public_domain,
        endpoint_url=settings.r2_endpoint_url,
    )


def execute_intake_job(
    job_id: str,
    *,
    db: Session,
    r2: R2ServiceProtocol,
    extractor: GeminiExtractorProtocol,
    settings: SettingsV2 | None = None,
    deferred_scheduler: Callable[[str, int], Any] | None = None,
    lat: float | None = None,
    lng: float | None = None,
) -> IngestionJob:
    """Núcleo del worker de ingesta: descarga R2 privado, visión en try/finally, Gemini, dedup y contratos v2."""
    cfg = settings or get_settings()
    seed_default_verticals(db)

    job = db.get(IngestionJob, job_id)
    if job is None:
        raise ValueError(f"IngestionJob no encontrado: {job_id}")

    job.status = "PROCESSING"
    job.updated_at_utc = utc_now()
    db.add(job)
    db.commit()

    raw_bytes = r2.get_private_bytes(job.r2_raw_key)
    vision_initial = process_adaptive_asset(
        raw_bytes,
        requested_asset_type=job.asset_type,
    )

    extraction = extractor.extract(
        image_jpeg_bytes=vision_initial.card_jpeg_bytes,
        asset_type=job.asset_type,
        zone_id=job.zone_id,
    )

    if not extraction.is_commerce_or_service:
        job.status = "REJECTED"
        job.rejection_reason = (
            extraction.rejection_reason
            or "El archivo no corresponde a un comercio ni proveedor de servicios válido."
        )
        job.updated_at_utc = utc_now()
        db.add(job)
        db.commit()
        return job

    crop_bboxes = {
        item.sku: item.bbox
        for item in extraction.items
        if item.is_real_product_crop and item.bbox and len(item.bbox) == 4
    }
    if crop_bboxes:
        vision_final = process_adaptive_asset(
            raw_bytes,
            requested_asset_type=job.asset_type,
            crop_bboxes=crop_bboxes,
        )
    else:
        vision_final = vision_initial

    card_public_key = f"cards/{job.id}.jpg"
    card_image_url = r2.put_public_bytes(
        card_public_key, vision_final.card_jpeg_bytes, "image/jpeg"
    )

    crop_urls: dict[str, str] = {}
    for sku, png_bytes in vision_final.crop_pngs.items():
        safe_sku = re.sub(r"[^a-zA-Z0-9_-]", "-", sku).strip("-") or "item"
        crop_key = f"crops/{job.id}_{safe_sku}.png"
        crop_urls[sku] = r2.put_public_bytes(crop_key, png_bytes, "image/png")

    vertical_row = db.scalar(
        select(VerticalRegistry).where(
            VerticalRegistry.vertical_code == extraction.target_vertical,
            VerticalRegistry.is_active.is_(True),
        )
    )
    if vertical_row is None or vertical_row.routing_mode == "DEFERRED_LABS":
        resolved_vertical = "PENDING_LABS"
        vertical_exists = False
        routing_status = "DEFERRED_LABS_QUEUE"
        routing_mode = "DEFERRED_LABS_1_2H"
    else:
        resolved_vertical = vertical_row.vertical_code
        vertical_exists = True
        routing_status = "IMMEDIATE_PROVISIONED"
        routing_mode = "IMMEDIATE"

    whatsapp_e164 = normalize_e164(extraction.whatsapp_e164) or "+51999999999"
    merchant, dedup_status = upsert_or_merge_merchant(
        db,
        business_name=extraction.business_name or "Comercio eOlimpo",
        whatsapp_e164=whatsapp_e164,
        ruc=extraction.ruc,
        zone_id=job.zone_id,
        lat=lat,
        lng=lng,
        target_vertical=resolved_vertical,
        automation_score=extraction.automation_score,
    )

    slug = _build_slug(merchant.business_name, job.id)
    public_url = f"{cfg.smart_card_public_base_url.rstrip('/')}/{slug}"

    smart_card_contract: dict[str, Any] = {
        "schema_version": "2.0.0",
        "card_id": job.id,
        "slug": slug,
        "public_url": public_url,
        "visibility": "PUBLIC_PUBLISHED",
        "target_vertical": resolved_vertical,
        "routing_status": routing_status,
        "media": {
            "card_image_url": card_image_url,
            "card_width": vision_final.width,
            "card_height": vision_final.height,
            "asset_format": vision_final.asset_format,
            "raw_source_ref": job.r2_raw_key,
        },
        "merchant": {
            "name": merchant.business_name,
            "category": extraction.category,
            "whatsapp_e164": whatsapp_e164,
            "ruc": merchant.ruc,
            "zone_id": merchant.zone_id,
            "location_label": extraction.location_label,
            "geo": {"lat": lat, "lng": lng} if (lat is not None and lng is not None) else None,
        },
        "items": [
            {
                "sku": item.sku,
                "title": item.title,
                "kind": item.kind,
                "price_pen": item.price_pen,
                "image_url": crop_urls.get(item.sku),
                "is_real_product_crop": bool(crop_urls.get(item.sku)),
            }
            for item in extraction.items
        ],
        "diagnostic_summary": {
            "automation_score": extraction.automation_score,
            "maturity_level": extraction.maturity_level,
            "missing_channels": list(extraction.missing_channels),
        },
        "vertical_metadata": {
            "domain_category": extraction.domain_category,
            "deduplication_status": dedup_status,
        },
    }

    issued_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    provision_envelope: dict[str, Any] = {
        "envelope_version": "2.0.0",
        "event_id": str(uuid.uuid4()),
        "idempotency_key": job.idempotency_key,
        "issued_at_utc": issued_at,
        "source": {
            "system": "olimpo-ingesta-v2",
            "channel": "FIELD_APP",
            "submitted_by_user_id": job.user_id,
            "seller_code": None,
            "asset_type": job.asset_type,
        },
        "triage": {
            "status": "ADMITTED",
            "domain_category": extraction.domain_category,
            "target_vertical": resolved_vertical,
            "vertical_exists": vertical_exists,
            "routing_mode": routing_mode,
            "confidence_score": extraction.confidence_score,
            "deduplication_status": dedup_status,
        },
        "merchant": {
            "business_name": merchant.business_name,
            "whatsapp_e164": whatsapp_e164,
            "ruc": merchant.ruc,
            "location": {
                "zone_id": merchant.zone_id,
                "label": extraction.location_label,
            },
            "social_channels": None,
        },
        "diagnostic": {
            "template_version": "2.0.0",
            "automation_score": extraction.automation_score,
            "maturity_level": extraction.maturity_level,
            "recommended_services": list(extraction.recommended_services),
        },
        "smart_card": {
            "card_id": job.id,
            "slug": slug,
            "public_url": public_url,
        },
        "collections_config": {
            "yape_verification_enabled": True,
            "plin_verification_enabled": True,
            "preferred_gateway": "CULQI",
        },
        "vertical_payload": {
            "items_count": len(extraction.items),
        },
        "signature_algorithm": "HMAC-SHA256",
    }

    envelope_signature = sign_provision_envelope(
        provision_envelope,
        cfg.olimpo_envelope_hmac_secret or "dev-placeholder-hmac",
    )

    deferred_countdown: int | None = None
    if resolved_vertical == "PENDING_LABS":
        low = min(cfg.deferred_labs_min_seconds, cfg.deferred_labs_max_seconds)
        high = max(cfg.deferred_labs_min_seconds, cfg.deferred_labs_max_seconds)
        deferred_countdown = random.randint(low, high)
        if deferred_scheduler is not None:
            deferred_scheduler(job.id, deferred_countdown)
        else:
            dispatch_deferred_labs.apply_async(
                args=[job.id],
                queue="q_labs_deferred",
                countdown=deferred_countdown,
            )
        job.status = "PENDING_LABS"
    else:
        job.status = "COMPLETED"

    job.merchant_id = merchant.id
    job.result_payload = {
        "smart_card_contract": smart_card_contract,
        "provision_envelope": provision_envelope,
        "provision_signature": envelope_signature,
        "deferred_countdown_seconds": deferred_countdown,
    }
    job.updated_at_utc = utc_now()
    db.add(job)
    db.commit()
    return job


@celery_app.task(
    bind=True,
    name="v2.workers.tasks.process_intake_job",
    queue="q_intake_realtime",
    acks_late=True,
    max_retries=3,
)
def process_intake_job(self, job_id: str) -> dict[str, Any]:
    """Tarea Celery con reintentos exponenciales (`2^n + jitter`) y envío a `q_dead_letter`."""
    settings = get_settings()
    session_factory = make_session_factory()
    db = session_factory()
    try:
        r2 = _build_r2_from_settings(settings)
        extractor = GeminiV2Extractor(settings)
        job = execute_intake_job(job_id, db=db, r2=r2, extractor=extractor, settings=settings)
        return {"job_id": job.id, "status": job.status}
    except Exception as exc:
        retry_idx = self.request.retries
        if retry_idx < self.max_retries:
            countdown = (2 ** retry_idx) + random.uniform(0.2, 1.0)
            raise self.retry(exc=exc, countdown=countdown)
        record_dead_letter.apply_async(
            args=[job_id, repr(exc)],
            queue="q_dead_letter",
        )
        job = db.get(IngestionJob, job_id)
        if job is not None:
            job.status = "FAILED"
            job.rejection_reason = f"Movido a dead-letter tras {self.max_retries} reintentos."
            job.updated_at_utc = utc_now()
            db.add(job)
            db.commit()
        raise
    finally:
        db.close()


@celery_app.task(name="v2.workers.tasks.dispatch_deferred_labs", queue="q_labs_deferred")
def dispatch_deferred_labs(job_id: str) -> dict[str, str]:
    """Despacho diferido (1–2 h) hacia Olimpo Labs para rubros nuevos PENDING_LABS."""
    logger.info("Despachando job_id=%s hacia Olimpo Labs en cola diferida.", job_id)
    return {"job_id": job_id, "dispatched_to": "olimpo-labs"}


@celery_app.task(name="v2.workers.tasks.record_dead_letter", queue="q_dead_letter")
def record_dead_letter(job_id: str, error_trace: str) -> dict[str, str]:
    """Registra fallos agotados en la cola de dead-letter para auditoría."""
    logger.error("Dead-letter job_id=%s | trace=%s", job_id, error_trace)
    return {"job_id": job_id, "status": "DEAD_LETTER_RECORDED"}
