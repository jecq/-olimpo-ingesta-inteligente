from __future__ import annotations

import json

import httpx
from sqlalchemy import select

from v2.models.entities import DiagnosticAudit, ProvisioningEvent, SmartCard
from v2.services.provisioning.dispatcher import (
    ProvisioningDispatcher,
    sign_provision_envelope,
)
from v2.tests.conftest import (
    TEST_ENVELOPE_SECRET,
    make_test_image_jpeg,
    validate_against_schema,
)
from v2.workers.tasks import execute_intake_job
from v2.workers.triage.classifier import AuditEvidenceFlags, TriageExtractionResult


class Phase2StubClassifier:
    def __init__(self, target_vertical: str, confidence_score: float, business_name: str) -> None:
        self.target_vertical = target_vertical
        self.confidence_score = confidence_score
        self.business_name = business_name

    def classify_image(self, *, image_jpeg_bytes: bytes, asset_type: str, zone_id=None):
        return TriageExtractionResult(
            triage_decision="ADMITTED",
            domain_category="COMMERCE_PRODUCTS",
            target_vertical=self.target_vertical,
            confidence_score=self.confidence_score,
            business_name=self.business_name,
            whatsapp_e164="+51966554433",
            location_label="Av. Benavides 1230, Miraflores",
            audit_evidence=AuditEvidenceFlags(
                has_whatsapp=True,
                has_physical_address=True,
            ),
        )


def test_signed_provisioning_success_retry_and_dlq_plus_job_details_and_public_card(
    v2_env, make_google_jwt
):
    client = v2_env["client"]
    r2 = v2_env["r2"]
    db_factory = v2_env["db_factory"]
    seller_jwt = make_google_jwt(sub="sub-seller-01", email="seller1@eolimpo.pe")

    # Caso 1: Éxito después de 1 fallo 503 -> verifica HMAC-SHA256 y persistencia completa
    captured_headers: list[dict[str, str]] = []
    attempt_counter = {"n": 0}

    def _retry_then_ok_handler(request: httpx.Request) -> httpx.Response:
        attempt_counter["n"] += 1
        captured_headers.append(dict(request.headers))
        body = json.loads(request.content.decode("utf-8"))
        expected_sig = sign_provision_envelope(body, TEST_ENVELOPE_SECRET)
        assert request.headers["x-olimpo-signature"] == expected_sig
        assert request.headers["x-idempotency-key"].startswith("prov-")
        if attempt_counter["n"] == 1:
            return httpx.Response(503, text="Temporalmente ocupado")
        return httpx.Response(200, json={"external_tenant_id": "tenant-optisalud-901"})

    r2.put_private_bytes("raw/usr-seller-01/prov-ok.jpg", make_test_image_jpeg(), "image/jpeg")
    c_ok = client.post(
        "/api/v2/intake/commit",
        headers={"Authorization": f"Bearer {seller_jwt}", "Idempotency-Key": "idem-prov-ok-01"},
        json={"object_key": "raw/usr-seller-01/prov-ok.jpg", "asset_type": "BUSINESS_CARD"},
    ).json()

    dispatcher = ProvisioningDispatcher(
        hmac_secret=TEST_ENVELOPE_SECRET,
        transport=httpx.MockTransport(_retry_then_ok_handler),
        sleep_fn=lambda _s: None,
        max_attempts=3,
    )

    with db_factory() as db:
        job = execute_intake_job(
            c_ok["job_id"],
            db=db,
            r2=r2,
            extractor=Phase2StubClassifier("OptiSalud", 0.96, "Botica Vida Natural"),
            settings=v2_env["settings"],
            provisioning_dispatcher=dispatcher,
        )
        assert job.status == "COMPLETED"
        prov_row = db.scalar(select(ProvisioningEvent).where(ProvisioningEvent.job_id == job.id))
        audit_row = db.scalar(select(DiagnosticAudit).where(DiagnosticAudit.job_id == job.id))
        card_row = db.scalar(select(SmartCard).where(SmartCard.job_id == job.id))
        assert prov_row is not None
        assert prov_row.delivery_status == "DELIVERED"
        assert prov_row.http_status_code == 200
        assert prov_row.attempts == 2
        assert prov_row.external_tenant_id == "tenant-optisalud-901"
        assert audit_row is not None and audit_row.automation_score == 11
        assert card_row is not None

        slug = card_row.slug

    # Endpoint GET /api/v2/intake/jobs/{job_id} incluye diagnóstico y evento de provisión
    job_detail = client.get(
        f"/api/v2/intake/jobs/{c_ok['job_id']}",
        headers={"Authorization": f"Bearer {seller_jwt}"},
    )
    assert job_detail.status_code == 200
    detail_json = job_detail.json()
    assert detail_json["diagnostic_audit"]["maturity_level"] == "NIVEL_0_ANALOGICO_PURO"
    assert detail_json["provisioning_event"]["delivery_status"] == "DELIVERED"
    assert detail_json["provisioning_event"]["external_tenant_id"] == "tenant-optisalud-901"

    # Endpoint público controlado GET /api/v2/cards/{slug}
    pub_card = client.get(f"/api/v2/cards/{slug}")
    assert pub_card.status_code == 200
    pub_json = pub_card.json()
    assert "raw_source_ref" not in pub_json["media"]
    validate_against_schema(pub_json, "SmartCardAssetContract.v2.schema.json")

    # Si visibilidad cambia a PRIVATE_DRAFT -> 404
    with db_factory() as db:
        card_row = db.scalar(select(SmartCard).where(SmartCard.slug == slug))
        card_row.visibility = "PRIVATE_DRAFT"
        db.add(card_row)
        db.commit()
    assert client.get(f"/api/v2/cards/{slug}").status_code == 404

    # Caso 2: Error HTTP persistente 500 -> agotamiento de reintentos + DEAD_LETTER + DLQ callback
    dlq_calls: list[tuple[str, str]] = []
    r2.put_private_bytes("raw/usr-seller-01/prov-dlq.jpg", make_test_image_jpeg(), "image/jpeg")
    c_dlq = client.post(
        "/api/v2/intake/commit",
        headers={"Authorization": f"Bearer {seller_jwt}", "Idempotency-Key": "idem-prov-dlq-02"},
        json={"object_key": "raw/usr-seller-01/prov-dlq.jpg", "asset_type": "BUSINESS_CARD"},
    ).json()
    dlq_dispatcher = ProvisioningDispatcher(
        hmac_secret=TEST_ENVELOPE_SECRET,
        transport=httpx.MockTransport(lambda _req: httpx.Response(500, text="Internal Server Error")),
        sleep_fn=lambda _s: None,
        max_attempts=3,
    )
    with db_factory() as db:
        execute_intake_job(
            c_dlq["job_id"],
            db=db,
            r2=r2,
            extractor=Phase2StubClassifier("OptiModa", 0.94, "Confecciones Andes"),
            settings=v2_env["settings"],
            provisioning_dispatcher=dlq_dispatcher,
            dlq_callback=lambda j_id, trace: dlq_calls.append((j_id, trace)),
        )
        dlq_row = db.scalar(
            select(ProvisioningEvent).where(ProvisioningEvent.job_id == c_dlq["job_id"])
        )
        assert dlq_row.delivery_status == "DEAD_LETTER"
        assert dlq_row.attempts == 3
        assert len(dlq_calls) == 1
        assert dlq_calls[0][0] == c_dlq["job_id"]


def test_low_confidence_routes_to_pending_labs_deferred_queue_1_to_2h(v2_env, make_google_jwt):
    client = v2_env["client"]
    r2 = v2_env["r2"]
    db_factory = v2_env["db_factory"]
    seller_jwt = make_google_jwt(sub="sub-seller-01", email="seller1@eolimpo.pe")

    r2.put_private_bytes("raw/usr-seller-01/lowconf.jpg", make_test_image_jpeg(), "image/jpeg")
    c_low = client.post(
        "/api/v2/intake/commit",
        headers={"Authorization": f"Bearer {seller_jwt}", "Idempotency-Key": "idem-lowconf-001"},
        json={"object_key": "raw/usr-seller-01/lowconf.jpg", "asset_type": "BUSINESS_CARD"},
    ).json()

    scheduled: list[tuple[str, int]] = []
    with db_factory() as db:
        job = execute_intake_job(
            c_low["job_id"],
            db=db,
            r2=r2,
            # Vertical conocido pero confidence < 0.80 -> debe ir a PENDING_LABS (cola diferida 1–2h)
            extractor=Phase2StubClassifier("OptiTech", 0.65, "Taller Electrónico Norte"),
            settings=v2_env["settings"],
            deferred_scheduler=lambda j_id, secs: scheduled.append((j_id, secs)),
        )
        assert job.status == "PENDING_LABS"
        assert len(scheduled) == 1
        assert 3600 <= scheduled[0][1] <= 7200

        prov_row = db.scalar(
            select(ProvisioningEvent).where(ProvisioningEvent.job_id == job.id)
        )
        assert prov_row.target_vertical == "PENDING_LABS"
        assert prov_row.routing_mode == "DEFERRED_LABS_1_2H"
        assert prov_row.delivery_status == "SCHEDULED_LABS"
        assert prov_row.scheduled_for_utc is not None
