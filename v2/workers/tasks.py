from __future__ import annotations

import logging
import random
import re
import uuid
from collections.abc import Callable
from datetime import timedelta
from typing import Any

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
from v2.models.entities import (
    DiagnosticAudit,
    IngestionJob,
    ProvisioningEvent,
    SmartCard,
    utc_now,
)
from v2.services.provisioning.dispatcher import (
    ProvisioningDispatcher,
    sign_provision_envelope,
)
from v2.services.r2.client import CloudflareR2Service, R2ServiceProtocol
from v2.workers.auditor.contracts import build_and_validate_contracts
from v2.workers.auditor.engine import evaluate_digital_maturity
from v2.workers.parsers.catalog_parser import parse_catalog_bytes
from v2.workers.triage.classifier import (
    AuditEvidenceFlags,
    GeminiTriageClassifier,
    TriageExtractionResult,
    TriageItemCandidate,
    resolve_vertical_routing,
)
from v2.workers.vision.pipeline import UnreadableImageError, process_adaptive_asset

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


def _adapt_legacy_extraction(legacy_out: Any) -> TriageExtractionResult:
    """Compatibilidad limpia entre `StructuredExtractionOutput` (Fase 1) y `TriageExtractionResult`."""
    if isinstance(legacy_out, TriageExtractionResult):
        return legacy_out

    missing = set(getattr(legacy_out, "missing_channels", []) or [])
    evidence = AuditEvidenceFlags(
        has_website="website" not in missing,
        has_ecommerce="ecommerce" not in missing,
        has_facebook_fanpage="facebook" not in missing,
        has_instagram="instagram" not in missing,
        has_tiktok="tiktok" not in missing,
        has_whatsapp=bool(getattr(legacy_out, "whatsapp_e164", None)),
        has_whatsapp_business="whatsapp_business" not in missing,
        has_structured_catalog="catalog" not in missing,
        has_visible_prices=any(getattr(i, "price_pen", None) is not None for i in legacy_out.items),
        has_physical_address=bool(getattr(legacy_out, "location_label", None)),
        has_google_maps_pin="google_maps" not in missing,
        accepts_yape_or_plin="digital_payments" not in missing,
        has_verified_gateway_or_antifraud="digital_payments" not in missing,
    )
    items = [
        TriageItemCandidate(
            sku=i.sku,
            title=i.title,
            kind=i.kind,
            price_pen=i.price_pen,
            is_real_product_crop=i.is_real_product_crop,
            bbox=i.bbox,
        )
        for i in legacy_out.items
    ]
    decision = (
        "ADMITTED" if getattr(legacy_out, "is_commerce_or_service", True) else "REJECTED_OUT_OF_SCOPE"
    )
    return TriageExtractionResult(
        triage_decision=decision,
        rejection_reason=getattr(legacy_out, "rejection_reason", None),
        domain_category=legacy_out.domain_category,
        target_vertical=legacy_out.target_vertical,
        confidence_score=legacy_out.confidence_score,
        business_name=legacy_out.business_name,
        category=legacy_out.category,
        whatsapp_e164=legacy_out.whatsapp_e164,
        ruc=legacy_out.ruc,
        location_label=legacy_out.location_label,
        audit_evidence=evidence,
        items=items,
    )


def _is_tabular_catalog(object_key: str, raw_bytes: bytes) -> bool:
    key_lower = object_key.lower()
    if key_lower.endswith((".xlsx", ".xlsm", ".csv", ".pdf")):
        return True
    return raw_bytes.startswith(b"%PDF")


def execute_intake_job(
    job_id: str,
    *,
    db: Session,
    r2: R2ServiceProtocol,
    extractor: Any,
    settings: SettingsV2 | None = None,
    deferred_scheduler: Callable[[str, int], Any] | None = None,
    provisioning_dispatcher: ProvisioningDispatcher | None = None,
    dlq_callback: Callable[[str, str], Any] | None = None,
    lat: float | None = None,
    lng: float | None = None,
) -> IngestionJob:
    """Pipeline clínico completo: parsers sin OpenCV, visión multi-formato, triaje, auditoría y bus HMAC."""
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

    if job.asset_type == "CATALOG_FILE" and _is_tabular_catalog(job.r2_raw_key, raw_bytes):
        parsed = parse_catalog_bytes(raw_bytes, object_key=job.r2_raw_key)
        if not parsed.items and not parsed.raw_text_excerpt.strip():
            job.status = "REJECTED_UNREADABLE"
            job.rejection_reason = "El catálogo no contiene filas o texto legible para procesar."
            job.updated_at_utc = utc_now()
            db.add(job)
            db.commit()
            return job

        if hasattr(extractor, "classify_catalog_text"):
            raw_triage = extractor.classify_catalog_text(
                catalog_excerpt=parsed.raw_text_excerpt,
                items_count=len(parsed.items),
                zone_id=job.zone_id,
            )
            triage = _adapt_legacy_extraction(raw_triage)
        else:
            triage = TriageExtractionResult(
                triage_decision="ADMITTED",
                domain_category="COMMERCE_PRODUCTS",
                target_vertical="PENDING_LABS",
                confidence_score=0.75,
                business_name="Catálogo Importado",
                audit_evidence=AuditEvidenceFlags(
                    has_structured_catalog=parsed.has_structured_catalog,
                    has_visible_prices=parsed.has_visible_prices,
                ),
            )

        if triage.triage_decision != "ADMITTED":
            job.status = triage.triage_decision
            job.rejection_reason = (
                triage.rejection_reason
                or "El catálogo no corresponde a un comercio ni proveedor de servicios válido."
            )
            job.updated_at_utc = utc_now()
            db.add(job)
            db.commit()
            return job

        triage.audit_evidence.has_structured_catalog = (
            triage.audit_evidence.has_structured_catalog or parsed.has_structured_catalog
        )
        triage.audit_evidence.has_visible_prices = (
            triage.audit_evidence.has_visible_prices or parsed.has_visible_prices
        )

        card_width = 1080
        card_height = 1080
        asset_format = "CATALOG_FILE"
        card_image_url = f"https://{cfg.r2_public_domain}/public-assets/catalog-placeholder.jpg"
        items_payload = [
            {
                "sku": item.sku,
                "title": item.title,
                "kind": item.kind,
                "price_pen": item.price_pen,
                "image_url": None,
                "is_real_product_crop": False,
            }
            for item in parsed.items
        ]
    else:
        try:
            vision_initial = process_adaptive_asset(
                raw_bytes,
                requested_asset_type=job.asset_type,
                enforce_readability=True,
            )
        except UnreadableImageError as exc:
            job.status = "REJECTED_UNREADABLE"
            job.rejection_reason = str(exc)
            job.updated_at_utc = utc_now()
            db.add(job)
            db.commit()
            return job

        if hasattr(extractor, "classify_image"):
            raw_triage = extractor.classify_image(
                image_jpeg_bytes=vision_initial.card_jpeg_bytes,
                asset_type=job.asset_type,
                zone_id=job.zone_id,
            )
        else:
            raw_triage = extractor.extract(
                image_jpeg_bytes=vision_initial.card_jpeg_bytes,
                asset_type=job.asset_type,
                zone_id=job.zone_id,
            )
        triage = _adapt_legacy_extraction(raw_triage)

        if triage.triage_decision != "ADMITTED":
            job.status = triage.triage_decision
            job.rejection_reason = (
                triage.rejection_reason
                or "El archivo no corresponde a un comercio ni proveedor de servicios válido."
            )
            job.updated_at_utc = utc_now()
            db.add(job)
            db.commit()
            return job

        crop_bboxes = {
            item.sku: item.bbox
            for item in triage.items
            if item.is_real_product_crop and item.bbox and len(item.bbox) == 4
        }
        if crop_bboxes:
            vision_final = process_adaptive_asset(
                raw_bytes,
                requested_asset_type=job.asset_type,
                crop_bboxes=crop_bboxes,
                enforce_readability=False,
            )
        else:
            vision_final = vision_initial

        card_image_url = r2.put_public_bytes(
            f"cards/{job.id}.jpg", vision_final.card_jpeg_bytes, "image/jpeg"
        )

        crop_urls: dict[str, str] = {}
        for sku, png_bytes in vision_final.crop_pngs.items():
            safe_sku = re.sub(r"[^a-zA-Z0-9_-]", "-", sku).strip("-") or "item"
            crop_urls[sku] = r2.put_public_bytes(
                f"crops/{job.id}_{safe_sku}.png", png_bytes, "image/png"
            )

        card_width = vision_final.width
        card_height = vision_final.height
        asset_format = vision_final.asset_format
        items_payload = [
            {
                "sku": item.sku,
                "title": item.title,
                "kind": item.kind,
                "price_pen": item.price_pen,
                "image_url": crop_urls.get(item.sku),
                "is_real_product_crop": bool(crop_urls.get(item.sku)),
            }
            for item in triage.items
        ]

    # Enrutamiento contra vertical_registry + umbral >= 0.80
    (
        resolved_vertical,
        vertical_exists,
        routing_status,
        routing_mode,
        target_webhook_url,
    ) = resolve_vertical_routing(
        db,
        target_vertical=triage.target_vertical,
        confidence_score=triage.confidence_score,
    )

    # Evaluación determinista de madurez digital contra schemas/v2/master_audit_template.json
    evidence_dict = triage.audit_evidence.model_dump()
    if triage.whatsapp_e164:
        evidence_dict["has_whatsapp"] = True
    if triage.location_label:
        evidence_dict["has_physical_address"] = True
    audit = evaluate_digital_maturity(evidence_dict)

    whatsapp_e164 = normalize_e164(triage.whatsapp_e164) or "+51999999999"
    merchant, dedup_status = upsert_or_merge_merchant(
        db,
        business_name=triage.business_name or "Comercio eOlimpo",
        whatsapp_e164=whatsapp_e164,
        ruc=triage.ruc,
        zone_id=job.zone_id,
        lat=lat,
        lng=lng,
        target_vertical=resolved_vertical,
        automation_score=audit.automation_score,
    )

    slug = _build_slug(merchant.business_name, job.id)
    public_url = f"{cfg.smart_card_public_base_url.rstrip('/')}/c/{slug}"
    event_id = str(uuid.uuid4())

    smart_card_contract, provision_envelope = build_and_validate_contracts(
        card_id=job.id,
        slug=slug,
        public_url=public_url,
        target_vertical=resolved_vertical,
        vertical_exists=vertical_exists,
        routing_status=routing_status,
        routing_mode=routing_mode,
        card_image_url=card_image_url,
        card_width=card_width,
        card_height=card_height,
        asset_format=asset_format,
        raw_source_ref=job.r2_raw_key,
        asset_type=job.asset_type,
        submitted_by_user_id=job.user_id,
        idempotency_key=job.idempotency_key,
        domain_category=triage.domain_category,
        confidence_score=triage.confidence_score,
        deduplication_status=dedup_status,
        business_name=merchant.business_name,
        category=triage.category,
        whatsapp_e164=whatsapp_e164,
        ruc=merchant.ruc,
        zone_id=merchant.zone_id,
        location_label=triage.location_label,
        lat=lat,
        lng=lng,
        social_channels=triage.social_channels_dict(),
        items_payload=items_payload,
        audit=audit,
        visibility="PUBLIC_PUBLISHED",
        event_id=event_id,
    )

    envelope_signature = sign_provision_envelope(
        provision_envelope,
        cfg.olimpo_envelope_hmac_secret or "dev-placeholder-hmac",
    )

    # Persistencia Fase 2: DiagnosticAudit + SmartCard + ProvisioningEvent
    audit_row = DiagnosticAudit(
        job_id=job.id,
        merchant_id=merchant.id,
        template_version=audit.template_version,
        automation_score=audit.automation_score,
        maturity_level=audit.maturity_level,
        checklist_json=audit.checklist,
        missing_channels_json=audit.missing_channels,
        recommended_services_json=audit.recommended_services,
        partial_pen=audit.partial_pen,
        integral_pen=audit.integral_pen,
    )
    smart_card_row = SmartCard(
        card_id=job.id,
        slug=slug,
        job_id=job.id,
        merchant_id=merchant.id,
        target_vertical=resolved_vertical,
        routing_status=routing_status,
        visibility="PUBLIC_PUBLISHED",
        public_url=public_url,
        contract_payload_json=smart_card_contract,
    )

    deferred_countdown: int | None = None
    scheduled_for_utc = None
    delivery_status = "PENDING"

    if resolved_vertical == "PENDING_LABS":
        low = min(cfg.deferred_labs_min_seconds, cfg.deferred_labs_max_seconds)
        high = max(cfg.deferred_labs_min_seconds, cfg.deferred_labs_max_seconds)
        deferred_countdown = random.randint(low, high)
        scheduled_for_utc = utc_now() + timedelta(seconds=deferred_countdown)
        delivery_status = "SCHEDULED_LABS"

    provision_event_row = ProvisioningEvent(
        event_id=event_id,
        idempotency_key=f"prov-{job.idempotency_key}",
        job_id=job.id,
        merchant_id=merchant.id,
        target_vertical=resolved_vertical,
        routing_mode=routing_mode,
        envelope_payload_json=provision_envelope,
        delivery_status=delivery_status,
        scheduled_for_utc=scheduled_for_utc,
        attempts=0,
    )

    db.add(audit_row)
    db.add(smart_card_row)
    db.add(provision_event_row)
    job.merchant_id = merchant.id

    if resolved_vertical == "PENDING_LABS":
        if deferred_scheduler is not None:
            deferred_scheduler(job.id, deferred_countdown or 3600)
        else:
            dispatch_deferred_labs.apply_async(
                args=[job.id],
                queue="q_labs_deferred",
                countdown=deferred_countdown or 3600,
            )
        job.status = "PENDING_LABS"
    else:
        job.status = "COMPLETED"

    job.result_payload = {
        "smart_card_contract": smart_card_contract,
        "provision_envelope": provision_envelope,
        "provision_signature": envelope_signature,
        "deferred_countdown_seconds": deferred_countdown,
    }
    job.updated_at_utc = utc_now()
    db.add(job)
    db.commit()

    if resolved_vertical != "PENDING_LABS" and provisioning_dispatcher is not None:
        provisioning_dispatcher.dispatch(
            provision_event_row,
            target_webhook_url,
            db,
            dlq_callback=dlq_callback,
        )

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
        extractor = GeminiTriageClassifier(settings)
        dispatcher = ProvisioningDispatcher(
            hmac_secret=settings.olimpo_envelope_hmac_secret or "dev-placeholder-hmac"
        )
        job = execute_intake_job(
            job_id,
            db=db,
            r2=r2,
            extractor=extractor,
            settings=settings,
            provisioning_dispatcher=dispatcher,
            dlq_callback=lambda j_id, trace: record_dead_letter.apply_async(
                args=[j_id, trace],
                queue="q_dead_letter",
            ),
        )
        return {"job_id": job.id, "status": job.status}
    except Exception as exc:
        retry_idx = self.request.retries
        if retry_idx < self.max_retries:
            countdown = (2**retry_idx) + random.uniform(0.2, 1.0)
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
