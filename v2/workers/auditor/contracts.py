from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

import jsonschema

from v2.workers.auditor.engine import AuditEvaluationResult

SCHEMAS_DIR = Path(__file__).resolve().parents[3] / "schemas" / "v2"


@lru_cache(maxsize=8)
def _load_schema(filename: str) -> dict[str, Any]:
    return json.loads((SCHEMAS_DIR / filename).read_text(encoding="utf-8"))


def build_and_validate_contracts(
    *,
    card_id: str,
    slug: str,
    public_url: str,
    target_vertical: str,
    vertical_exists: bool,
    routing_status: str,
    routing_mode: str,
    card_image_url: str,
    card_width: int,
    card_height: int,
    asset_format: str,
    raw_source_ref: str,
    asset_type: str,
    submitted_by_user_id: str,
    idempotency_key: str,
    domain_category: str,
    confidence_score: float,
    deduplication_status: str,
    business_name: str,
    category: str,
    whatsapp_e164: str,
    ruc: str | None,
    zone_id: str | None,
    location_label: str | None,
    lat: float | None,
    lng: float | None,
    social_channels: dict[str, str] | None,
    items_payload: list[dict[str, Any]],
    audit: AuditEvaluationResult,
    visibility: str = "PUBLIC_PUBLISHED",
    channel: str = "FIELD_APP",
    event_id: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Ensambla y valida ambos JSON Schemas oficiales (`SmartCardAssetContract` y `OlimpoProvisionEnvelope`)."""
    smart_card_contract: dict[str, Any] = {
        "schema_version": "2.0.0",
        "card_id": card_id,
        "slug": slug,
        "public_url": public_url,
        "visibility": visibility,
        "target_vertical": target_vertical,
        "routing_status": routing_status,
        "media": {
            "card_image_url": card_image_url,
            "card_width": card_width,
            "card_height": card_height,
            "asset_format": asset_format,
            "raw_source_ref": raw_source_ref,
        },
        "merchant": {
            "name": business_name,
            "category": category,
            "whatsapp_e164": whatsapp_e164,
            "ruc": ruc,
            "zone_id": zone_id,
            "location_label": location_label,
            "geo": {"lat": lat, "lng": lng} if (lat is not None and lng is not None) else None,
        },
        "items": items_payload,
        "diagnostic_summary": {
            "automation_score": audit.automation_score,
            "maturity_level": audit.maturity_level,
            "missing_channels": audit.missing_channels,
        },
        "vertical_metadata": {
            "domain_category": domain_category,
            "deduplication_status": deduplication_status,
            "template_version": audit.template_version,
            "partial_pen": float(audit.partial_pen),
            "integral_pen": float(audit.integral_pen),
        },
    }

    issued_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    resolved_event_id = event_id or str(uuid.uuid4())
    provision_envelope: dict[str, Any] = {
        "envelope_version": "2.0.0",
        "event_id": resolved_event_id,
        "idempotency_key": idempotency_key,
        "issued_at_utc": issued_at,
        "source": {
            "system": "olimpo-ingesta-v2",
            "channel": channel,
            "submitted_by_user_id": submitted_by_user_id,
            "seller_code": None,
            "asset_type": asset_type,
        },
        "triage": {
            "status": "ADMITTED",
            "domain_category": domain_category,
            "target_vertical": target_vertical,
            "vertical_exists": vertical_exists,
            "routing_mode": routing_mode,
            "confidence_score": float(confidence_score),
            "deduplication_status": deduplication_status,
        },
        "merchant": {
            "business_name": business_name,
            "whatsapp_e164": whatsapp_e164,
            "ruc": ruc,
            "location": {
                "zone_id": zone_id,
                "label": location_label,
            },
            "social_channels": social_channels,
        },
        "diagnostic": {
            "template_version": audit.template_version,
            "automation_score": audit.automation_score,
            "maturity_level": audit.maturity_level,
            "recommended_services": audit.recommended_services,
            "partial_pen": float(audit.partial_pen),
            "integral_pen": float(audit.integral_pen),
            "missing_channels": audit.missing_channels,
        },
        "smart_card": {
            "card_id": card_id,
            "slug": slug,
            "public_url": public_url,
        },
        "collections_config": {
            "yape_verification_enabled": True,
            "plin_verification_enabled": True,
            "preferred_gateway": "CULQI",
        },
        "vertical_payload": {
            "items_count": len(items_payload),
            "items_preview": items_payload[:25],
        },
        "signature_algorithm": "HMAC-SHA256",
    }

    jsonschema.validate(
        instance=smart_card_contract,
        schema=_load_schema("SmartCardAssetContract.v2.schema.json"),
    )
    jsonschema.validate(
        instance=provision_envelope,
        schema=_load_schema("OlimpoProvisionEnvelope.v2.schema.json"),
    )
    return smart_card_contract, provision_envelope
