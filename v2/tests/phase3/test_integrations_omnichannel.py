from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient

from v2.integrations.opti_adapter.router import create_opti_receiver_router
from v2.integrations.opti_adapter.verifier import compute_canonical_hmac

REPO_ROOT = Path(__file__).resolve().parents[3]
N8N_WORKFLOW_PATH = (
    REPO_ROOT / "v2" / "integrations" / "n8n" / "whatsapp_intake_workflow.json"
)


def _sample_provision_envelope() -> dict[str, Any]:
    return {
        "envelope_version": "2.0.0",
        "event_id": "evt-opti-12345678",
        "idempotency_key": "prov-idem-0001",
        "issued_at_utc": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "source": {
            "system": "olimpo-ingesta-v2",
            "channel": "WHATSAPP_VERIFIED",
            "submitted_by_user_id": "usr-n8n-01",
            "seller_code": None,
            "asset_type": "BUSINESS_CARD",
        },
        "triage": {
            "status": "ADMITTED",
            "domain_category": "COMMERCE_PRODUCTS",
            "target_vertical": "OptiAbarrotes",
            "vertical_exists": True,
            "routing_mode": "IMMEDIATE",
            "confidence_score": 0.96,
            "deduplication_status": "NEW_MERCHANT",
        },
        "merchant": {
            "business_name": "Bodega Don Pepe",
            "whatsapp_e164": "+51987111222",
            "ruc": "20601234561",
            "location": {"zone_id": "LIM-SURCO"},
            "social_channels": None,
        },
        "diagnostic": {
            "template_version": "MASTER-AUDIT-2026-Q4",
            "automation_score": 25,
            "maturity_level": "NIVEL_1_PRESENCIA_INFORMAL",
            "recommended_services": [{"service_code": "SRV_WEB_SMART_CARD"}],
        },
        "smart_card": {
            "card_id": "card-12345678",
            "slug": "bodega-don-pepe-1234",
            "public_url": "https://tarjeta.olimpoenterprise.space/bodega-don-pepe-1234",
        },
        "collections_config": {
            "yape_verification_enabled": True,
            "plin_verification_enabled": True,
            "preferred_gateway": "CULQI",
        },
        "vertical_payload": {"items_count": 2},
        "signature_algorithm": "HMAC-SHA256",
    }


def test_n8n_whatsapp_workflow_has_zero_secrets_and_prefilters_before_download():
    raw_text = N8N_WORKFLOW_PATH.read_text(encoding="utf-8")
    workflow = json.loads(raw_text)

    # Sin secretos quemados
    for forbidden_marker in ("AQ.", "Bearer eyJ", "sk_live_", "whsec_", "r2_secret"):
        assert forbidden_marker not in raw_text

    nodes = {n["name"]: n for n in workflow["nodes"]}
    assert "Zero-Trust Pre-Filter (Before Media Download)" in nodes
    assert "Is Sender Linked & Active?" in nodes
    assert "Reply Google Registration Required (403)" in nodes
    assert "Download WhatsApp Media" in nodes
    assert "Commit Intake Job (Idempotent 202)" in nodes

    prefilter_url = nodes["Zero-Trust Pre-Filter (Before Media Download)"]["parameters"]["url"]
    assert "/api/v2/intake/whatsapp/prefilter" in prefilter_url
    assert "$env.OLIMPO_API_BASE_URL" in prefilter_url

    # Verifica que el pre-filtro ocurra ANTES de la bifurcación que descarga medios
    conns = workflow["connections"]
    prefilter_next = conns["Zero-Trust Pre-Filter (Before Media Download)"]["main"][0][0]["node"]
    assert prefilter_next == "Is Sender Linked & Active?"

    if_branches = conns["Is Sender Linked & Active?"]["main"]
    assert if_branches[0][0]["node"] == "Download WhatsApp Media"
    assert if_branches[1][0]["node"] == "Reply Google Registration Required (403)"

    # Idempotency-Key basada en wamid
    commit_headers = nodes["Commit Intake Job (Idempotent 202)"]["parameters"]["headerParameters"][
        "parameters"
    ]
    assert any(
        h["name"] == "Idempotency-Key" and "idempotency_key" in h["value"]
        for h in commit_headers
    )


def test_opti_adapter_hmac_verification_and_idempotency():
    secret = "opti-adapter-shared-secret"
    provisioned_calls: list[dict[str, Any]] = []

    def _on_provision(envelope: dict[str, Any]) -> str:
        provisioned_calls.append(envelope)
        return f"tenant-{len(provisioned_calls):03d}"

    app = FastAPI()
    app.include_router(create_opti_receiver_router(hmac_secret=secret, on_provision=_on_provision))
    client = TestClient(app)

    envelope = _sample_provision_envelope()
    raw_bytes = json.dumps(envelope, sort_keys=True, separators=(",", ":")).encode("utf-8")

    # Firma ausente o inválida -> 401
    assert (
        client.post(
            "/webhooks/olimpo/provision",
            content=raw_bytes,
            headers={"X-Idempotency-Key": "prov-idem-0001"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/webhooks/olimpo/provision",
            content=raw_bytes,
            headers={
                "X-Olimpo-Signature": "sha256=deadbeef",
                "X-Idempotency-Key": "prov-idem-0001",
            },
        ).status_code
        == 401
    )

    # Firma válida -> 200 y crea tenant
    sig = compute_canonical_hmac(envelope, secret)
    ok = client.post(
        "/webhooks/olimpo/provision",
        content=raw_bytes,
        headers={
            "X-Olimpo-Signature": sig,
            "X-Idempotency-Key": "prov-idem-0001",
            "Content-Type": "application/json",
        },
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["external_tenant_id"] == "tenant-001"
    assert body["idempotent_replay"] is False
    assert len(provisioned_calls) == 1

    # Reenvío idempotente -> 200 sin duplicar alta de tenant
    replay = client.post(
        "/webhooks/olimpo/provision",
        content=raw_bytes,
        headers={
            "X-Olimpo-Signature": sig,
            "X-Idempotency-Key": "prov-idem-0001",
            "Content-Type": "application/json",
        },
    )
    assert replay.status_code == 200
    assert replay.json()["external_tenant_id"] == "tenant-001"
    assert replay.json()["idempotent_replay"] is True
    assert len(provisioned_calls) == 1
