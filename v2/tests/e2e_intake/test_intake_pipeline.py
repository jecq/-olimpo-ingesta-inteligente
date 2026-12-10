from __future__ import annotations

import pytest
from sqlalchemy import func, select

from v2.models.entities import IngestionJob, MerchantMaster
from v2.tests.conftest import (
    TEST_ENVELOPE_SECRET,
    make_test_image_jpeg,
    validate_against_schema,
)
from v2.workers.extractor import ExtractedItem, StructuredExtractionOutput
from v2.workers.tasks import execute_intake_job, sign_provision_envelope


class StubExtractor:
    def __init__(self, output: StructuredExtractionOutput) -> None:
        self.output = output

    def extract(self, *, image_jpeg_bytes: bytes, asset_type: str, zone_id=None):
        assert len(image_jpeg_bytes) > 200
        return self.output


def test_r2_partition_and_ttl_constraints(v2_env):
    r2 = v2_env["r2"]

    with pytest.raises(ValueError):
        r2.generate_presigned_put("cards/illegal.jpg", "image/jpeg", ttl_seconds=300)

    with pytest.raises(ValueError):
        r2.generate_presigned_put("raw/u1/file.jpg", "image/jpeg", ttl_seconds=301)

    with pytest.raises(ValueError):
        r2.put_public_bytes("vouchers/leak.jpg", b"secret", "image/jpeg")


def test_e2e_presign_commit_idempotency_and_worker_contract_validation(v2_env, make_google_jwt):
    client = v2_env["client"]
    r2 = v2_env["r2"]
    dispatched = v2_env["dispatched_jobs"]
    db_factory = v2_env["db_factory"]
    seller_jwt = make_google_jwt(sub="sub-seller-01", email="seller1@eolimpo.pe")

    # 1) Presign válido hacia raw/* con TTL <= 300s
    presign_resp = client.post(
        "/api/v2/intake/presign",
        headers={"Authorization": f"Bearer {seller_jwt}"},
        json={
            "asset_type": "BROCHURE_FLYER",
            "mime_type": "image/jpeg",
            "size_bytes": 120_000,
            "zone_id": "LIM-SURCO",
        },
    )
    assert presign_resp.status_code == 200
    presign = presign_resp.json()
    assert presign["object_key"].startswith("raw/")
    assert presign["expires_in_seconds"] <= 300

    # 2) Subida directa a R2 privado (flyer vertical 800x1200 sin proporción forzada 1.6:1)
    r2.put_private_bytes(
        presign["object_key"],
        make_test_image_jpeg(width=800, height=1200),
        "image/jpeg",
    )

    # 3) Commit asíncrono (202 Accepted) + Idempotencia estricta
    commit_1 = client.post(
        "/api/v2/intake/commit",
        headers={"Authorization": f"Bearer {seller_jwt}", "Idempotency-Key": "idem-e2e-0001"},
        json={
            "job_id": presign["job_id"],
            "object_key": presign["object_key"],
            "asset_type": "BROCHURE_FLYER",
            "zone_id": "LIM-SURCO",
        },
    )
    assert commit_1.status_code == 202
    job_id = commit_1.json()["job_id"]
    assert len(dispatched) == 1

    commit_2 = client.post(
        "/api/v2/intake/commit",
        headers={"Authorization": f"Bearer {seller_jwt}", "Idempotency-Key": "idem-e2e-0001"},
        json={
            "job_id": "different-ignored-id",
            "object_key": presign["object_key"],
            "asset_type": "BROCHURE_FLYER",
        },
    )
    assert commit_2.status_code == 202
    assert commit_2.json()["job_id"] == job_id
    assert len(dispatched) == 1  # No re-encola tarea duplicada

    # 4) Ejecución real del worker + validación contra SmartCardAssetContract.v2 & OlimpoProvisionEnvelope.v2
    extractor = StubExtractor(
        StructuredExtractionOutput(
            is_commerce_or_service=True,
            domain_category="HYBRID_COMMERCE_SERVICE",
            target_vertical="OptiGastro",
            confidence_score=0.97,
            business_name="Cevichería Mar Azul",
            category="Restaurante y Pescados",
            whatsapp_e164="992692765",
            ruc="20601234561",
            location_label="Av. Aviación 2410, Surco",
            automation_score=42,
            maturity_level="NIVEL_1_PRESENCIA_INFORMAL",
            missing_channels=["website", "ecommerce", "digital_payments"],
            recommended_services=[{"code": "WEB_MINI", "setup_pen": 390.0}],
            items=[
                ExtractedItem(
                    sku="CEV-001",
                    title="Ceviche Clásico",
                    kind="PRODUCT",
                    price_pen=32.0,
                    is_real_product_crop=True,
                    bbox=[200, 120, 620, 480],
                )
            ],
        )
    )

    with db_factory() as db:
        job_count = db.scalar(select(func.count()).select_from(IngestionJob))
        assert job_count == 1
        completed = execute_intake_job(
            job_id,
            db=db,
            r2=r2,
            extractor=extractor,
            settings=v2_env["settings"],
            lat=-12.1191,
            lng=-77.0012,
        )
        assert completed.status == "COMPLETED"

    # 5) Consulta HTTP GET /api/v2/intake/jobs/{job_id}
    job_resp = client.get(
        f"/api/v2/intake/jobs/{job_id}",
        headers={"Authorization": f"Bearer {seller_jwt}"},
    )
    assert job_resp.status_code == 200
    payload = job_resp.json()["result_payload"]

    card_contract = payload["smart_card_contract"]
    envelope = payload["provision_envelope"]
    validate_against_schema(card_contract, "SmartCardAssetContract.v2.schema.json")
    validate_against_schema(envelope, "OlimpoProvisionEnvelope.v2.schema.json")

    assert card_contract["media"]["asset_format"] == "BROCHURE_FLYER"
    assert card_contract["media"]["card_width"] == 800
    assert card_contract["media"]["card_height"] == 1200
    assert card_contract["target_vertical"] == "OptiGastro"
    assert card_contract["items"][0]["image_url"].startswith("https://media.olimpoenterprise.space/crops/")

    expected_sig = sign_provision_envelope(envelope, TEST_ENVELOPE_SECRET)
    assert payload["provision_signature"] == expected_sig


def test_multikey_deduplication_and_deferred_pending_labs_queue(v2_env, make_google_jwt):
    client = v2_env["client"]
    r2 = v2_env["r2"]
    db_factory = v2_env["db_factory"]
    seller_jwt = make_google_jwt(sub="sub-seller-01", email="seller1@eolimpo.pe")

    # Primer comercio con whatsapp + RUC + GPS
    r2.put_private_bytes("raw/usr-seller-01/j-dedup-1.jpg", make_test_image_jpeg(), "image/jpeg")
    c1 = client.post(
        "/api/v2/intake/commit",
        headers={"Authorization": f"Bearer {seller_jwt}", "Idempotency-Key": "idem-dedup-001"},
        json={"object_key": "raw/usr-seller-01/j-dedup-1.jpg", "asset_type": "BUSINESS_CARD"},
    ).json()

    # Segundo envío con nombre distinto pero misma ubicación <= 50m -> debe fusionar (MERGED_EXISTING)
    r2.put_private_bytes("raw/usr-seller-01/j-dedup-2.jpg", make_test_image_jpeg(), "image/jpeg")
    c2 = client.post(
        "/api/v2/intake/commit",
        headers={"Authorization": f"Bearer {seller_jwt}", "Idempotency-Key": "idem-dedup-002"},
        json={"object_key": "raw/usr-seller-01/j-dedup-2.jpg", "asset_type": "FREE_PHOTO"},
    ).json()

    # Tercer envío con rubro nuevo -> PENDING_LABS + cola diferida 3600–7200s
    r2.put_private_bytes("raw/usr-seller-01/j-labs-3.jpg", make_test_image_jpeg(), "image/jpeg")
    c3 = client.post(
        "/api/v2/intake/commit",
        headers={"Authorization": f"Bearer {seller_jwt}", "Idempotency-Key": "idem-labs-003"},
        json={"object_key": "raw/usr-seller-01/j-labs-3.jpg", "asset_type": "BUSINESS_CARD"},
    ).json()

    scheduled: list[tuple[str, int]] = []
    with db_factory() as db:
        first = execute_intake_job(
            c1["job_id"],
            db=db,
            r2=r2,
            extractor=StubExtractor(
                StructuredExtractionOutput(
                    target_vertical="OptiHuevos",
                    business_name="Avícola San Juan",
                    whatsapp_e164="+51988777666",
                    ruc="20512345678",
                )
            ),
            settings=v2_env["settings"],
            lat=-12.10000,
            lng=-77.02000,
        )
        second = execute_intake_job(
            c2["job_id"],
            db=db,
            r2=r2,
            extractor=StubExtractor(
                StructuredExtractionOutput(
                    target_vertical="OptiHuevos",
                    business_name="Distribuidora San Juan",
                    whatsapp_e164=None,
                    ruc=None,
                )
            ),
            settings=v2_env["settings"],
            lat=-12.10018,  # ~20 metros de distancia (<= 50m)
            lng=-77.02005,
        )
        assert second.merchant_id == first.merchant_id
        assert (
            second.result_payload["provision_envelope"]["triage"]["deduplication_status"]
            == "MERGED_EXISTING"
        )

        labs_job = execute_intake_job(
            c3["job_id"],
            db=db,
            r2=r2,
            extractor=StubExtractor(
                StructuredExtractionOutput(
                    target_vertical="OptiVeterinariaNueva",
                    business_name="Clínica Exótica Pets",
                    whatsapp_e164="+51955444333",
                )
            ),
            settings=v2_env["settings"],
            deferred_scheduler=lambda j_id, secs: scheduled.append((j_id, secs)),
            lat=-12.05000,
            lng=-77.05000,
        )
        assert labs_job.status == "PENDING_LABS"
        assert len(scheduled) == 1
        assert scheduled[0][0] == c3["job_id"]
        assert 3600 <= scheduled[0][1] <= 7200
        validate_against_schema(
            labs_job.result_payload["smart_card_contract"],
            "SmartCardAssetContract.v2.schema.json",
        )
        validate_against_schema(
            labs_job.result_payload["provision_envelope"],
            "OlimpoProvisionEnvelope.v2.schema.json",
        )

        merchants_total = db.scalar(select(func.count()).select_from(MerchantMaster))
        assert merchants_total == 2
