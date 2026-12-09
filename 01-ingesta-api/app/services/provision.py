from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from app.schemas import CardIngestionResponse, ProvisionPreviewResponse


def build_provision_preview(
    card: CardIngestionResponse,
    selected_quote_mode: str = "integral",
    selected_asset_keys: Optional[List[str]] = None,
) -> ProvisionPreviewResponse:
    """Construye el contrato JSON desacoplado listo para despachar al SaaS Opti[NN]."""
    target_saas = card.classification.target_saas
    saas_slug = target_saas.lower()
    now = datetime.now(timezone.utc)

    idempotency_raw = f"{card.ingestion_id}:{target_saas}:{selected_quote_mode}"
    idempotency_key = hashlib.sha256(idempotency_raw.encode("utf-8")).hexdigest()[:32]

    audit = card.digital_gaps_audit
    if selected_quote_mode == "modular":
        if selected_asset_keys:
            chosen_items = [
                item for item in audit.modular_items if item.asset_key in selected_asset_keys
            ]
        else:
            chosen_items = list(audit.modular_items)
        quote_summary = {
            "mode": "modular",
            "currency": audit.currency,
            "items": [item.model_dump() for item in chosen_items],
            "setup_total_pen": round(sum(i.setup_pen for i in chosen_items), 2),
            "monthly_total_pen": round(sum(i.monthly_maintenance_pen for i in chosen_items), 2),
        }
    else:
        quote_summary = {
            "mode": "integral",
            "currency": audit.currency,
            "package_code": audit.integral_package.code,
            "package_name": audit.integral_package.name,
            "included_assets": audit.integral_package.included_assets,
            "setup_total_pen": audit.integral_package.setup_pen,
            "monthly_total_pen": audit.integral_package.monthly_maintenance_pen,
            "setup_savings_pen": audit.integral_package.setup_savings_pen,
        }

    payload = {
        "source_system": "olimpo-ingesta-inteligente",
        "ingestion_id": card.ingestion_id,
        "tenant_bootstrap": {
            "suggested_tenant_slug": (
                "".join(
                    ch if ch.isalnum() else "-"
                    for ch in card.merchant_profile.commercial_name.lower()
                ).strip("-")[:48]
                or f"negocio-{card.ingestion_id[:8]}"
            ),
            "target_saas": target_saas,
            "commercial_name": card.merchant_profile.commercial_name,
            "legal_name": card.merchant_profile.legal_name,
            "tax_id_ruc": card.merchant_profile.ruc,
            "sector": card.classification.sector,
            "category": card.classification.category,
            "subcategory": card.classification.subcategory,
            "classification_confidence": card.classification.confidence_score,
            "contact": {
                "phone": card.merchant_profile.phone,
                "whatsapp": card.merchant_profile.whatsapp,
                "email": card.merchant_profile.email,
                "address": card.merchant_profile.address,
                "website": card.merchant_profile.website,
                "social_media": card.merchant_profile.social_media.model_dump(),
            },
        },
        "tarjeta_viva_assets": {
            "rectified_card_image_url": card.card_image_url,
            "hotspots_count": len(card.interactive_hotspots),
            "interactive_hotspots": [hs.model_dump() for hs in card.interactive_hotspots],
        },
        "catalog_seed": {
            "currency": "PEN",
            "skus_count": len(card.products_detected),
            "items": [prod.model_dump() for prod in card.products_detected],
        },
        "field_sales_context": {
            "seller_id": card.capture_metadata.seller_id,
            "zone": card.capture_metadata.zone,
            "geolocation": {
                "lat": card.capture_metadata.lat,
                "lng": card.capture_metadata.lng,
            },
            "captured_at": card.created_at.isoformat(),
        },
        "digital_gaps_proposal": {
            "digital_maturity_score": audit.digital_maturity_score,
            "missing_assets": audit.missing_assets,
            "present_assets": audit.present_assets,
            "selected_quote": quote_summary,
        },
    }

    return ProvisionPreviewResponse(
        event_id=f"evt_{uuid.uuid4().hex[:16]}",
        idempotency_key=idempotency_key,
        generated_at=now,
        simulation_mode=True,
        target_saas=target_saas,
        webhook_target_pattern=f"https://api.{saas_slug}.eolimpo.internal/webhooks/v1/tenant-provision",
        headers_preview={
            "Content-Type": "application/json",
            "X-Olimpo-Source": "01-ingesta-api",
            "X-Olimpo-Target-SaaS": target_saas,
            "X-Idempotency-Key": idempotency_key,
            "X-Olimpo-Signature": "sha256=<hmac-computed-on-dispatch>",
        },
        payload=payload,
    )
