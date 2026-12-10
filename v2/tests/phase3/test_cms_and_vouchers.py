from __future__ import annotations

from decimal import Decimal

from v2.models.entities import DiagnosticAudit, IngestionJob, MerchantMaster, SmartCard
from v2.tests.conftest import make_test_image_jpeg, validate_against_schema


def _seed_merchant_card_and_audit(db_factory) -> tuple[str, str]:
    alpha_slug = "bodega-alpha-a1b2c3"
    beta_slug = "restaurante-beta-d4e5f6"

    with db_factory() as db:
        m_alpha = MerchantMaster(
            id="merch-alpha-01",
            business_name="Bodega Alpha",
            normalized_name="bodega alpha",
            whatsapp_e164="+51911000111",
            zone_id="LIM-SURCO",
            target_vertical="OptiAbarrotes",
            automation_score=24,
            owner_user_id="usr-merch-01",
        )
        m_beta = MerchantMaster(
            id="merch-beta-02",
            business_name="Restaurante Beta",
            normalized_name="restaurante beta",
            whatsapp_e164="+51922000222",
            zone_id="LIM-NORTE",
            target_vertical="OptiGastro",
            automation_score=40,
            owner_user_id="usr-merch-02",
        )
        db.add_all([m_alpha, m_beta])
        db.flush()

        job_alpha = IngestionJob(
            id="job-alpha-0001",
            user_id="usr-seller-01",
            idempotency_key="idem-cms-alpha-01",
            asset_type="BUSINESS_CARD",
            status="COMPLETED",
            r2_raw_key="raw/usr-seller-01/alpha.jpg",
            zone_id="LIM-SURCO",
            merchant_id="merch-alpha-01",
        )
        job_beta = IngestionJob(
            id="job-beta-0002",
            user_id="usr-seller-02",
            idempotency_key="idem-cms-beta-02",
            asset_type="BUSINESS_CARD",
            status="COMPLETED",
            r2_raw_key="raw/usr-seller-02/beta.jpg",
            zone_id="LIM-NORTE",
            merchant_id="merch-beta-02",
        )
        db.add_all([job_alpha, job_beta])
        db.flush()

        alpha_contract = {
            "schema_version": "2.0.0",
            "card_id": "job-alpha-0001",
            "slug": alpha_slug,
            "public_url": f"https://tarjeta.olimpoenterprise.space/{alpha_slug}",
            "visibility": "PUBLIC_PUBLISHED",
            "target_vertical": "OptiAbarrotes",
            "routing_status": "IMMEDIATE_PROVISIONED",
            "media": {
                "card_image_url": "https://media.olimpoenterprise.space/cards/job-alpha-0001.jpg",
                "card_width": 960,
                "card_height": 600,
                "asset_format": "BUSINESS_CARD_HORIZONTAL",
                "raw_source_ref": "raw/usr-seller-01/alpha.jpg",
            },
            "merchant": {
                "name": "Bodega Alpha",
                "category": "Abarrotes",
                "whatsapp_e164": "+51911000111",
                "zone_id": "LIM-SURCO",
            },
            "items": [
                {
                    "sku": "SKU-ARROZ-1",
                    "title": "Arroz Superior 5kg",
                    "kind": "PRODUCT",
                    "price_pen": 22.5,
                    "image_url": "https://media.olimpoenterprise.space/crops/job-alpha_arroz.png",
                    "is_real_product_crop": True,
                }
            ],
            "diagnostic_summary": {
                "automation_score": 24,
                "maturity_level": "NIVEL_1_PRESENCIA_INFORMAL",
                "missing_channels": ["website", "ecommerce", "digital_payments"],
            },
        }
        beta_contract = {
            "schema_version": "2.0.0",
            "card_id": "job-beta-0002",
            "slug": beta_slug,
            "public_url": f"https://tarjeta.olimpoenterprise.space/{beta_slug}",
            "visibility": "PUBLIC_PUBLISHED",
            "target_vertical": "OptiGastro",
            "routing_status": "IMMEDIATE_PROVISIONED",
            "media": {
                "card_image_url": "https://media.olimpoenterprise.space/cards/job-beta-0002.jpg",
                "card_width": 960,
                "card_height": 600,
                "asset_format": "BUSINESS_CARD_HORIZONTAL",
            },
            "merchant": {
                "name": "Restaurante Beta",
                "whatsapp_e164": "+51922000222",
                "zone_id": "LIM-NORTE",
            },
            "items": [],
            "diagnostic_summary": {
                "automation_score": 40,
                "maturity_level": "NIVEL_1_PRESENCIA_INFORMAL",
                "missing_channels": ["website"],
            },
        }

        db.add_all(
            [
                SmartCard(
                    card_id="job-alpha-0001",
                    slug=alpha_slug,
                    job_id="job-alpha-0001",
                    merchant_id="merch-alpha-01",
                    target_vertical="OptiAbarrotes",
                    routing_status="IMMEDIATE_PROVISIONED",
                    visibility="PUBLIC_PUBLISHED",
                    public_url=alpha_contract["public_url"],
                    contract_payload_json=alpha_contract,
                ),
                SmartCard(
                    card_id="job-beta-0002",
                    slug=beta_slug,
                    job_id="job-beta-0002",
                    merchant_id="merch-beta-02",
                    target_vertical="OptiGastro",
                    routing_status="IMMEDIATE_PROVISIONED",
                    visibility="PUBLIC_PUBLISHED",
                    public_url=beta_contract["public_url"],
                    contract_payload_json=beta_contract,
                ),
                DiagnosticAudit(
                    job_id="job-alpha-0001",
                    merchant_id="merch-alpha-01",
                    template_version="MASTER-AUDIT-2026-Q4",
                    automation_score=24,
                    maturity_level="NIVEL_1_PRESENCIA_INFORMAL",
                    checklist_json={"has_website": False, "has_whatsapp": True},
                    missing_channels_json=["website", "ecommerce", "digital_payments"],
                    recommended_services_json=[
                        {
                            "service_code": "SRV_WEB_SMART_CARD",
                            "name": "Tarjeta Digital Inteligente + Subdominio Olimpo",
                            "priority": "HIGH",
                            "reference_price_pen": 79.0,
                            "reason": "Sin presencia web propia",
                        }
                    ],
                    partial_pen=Decimal("396.00"),
                    integral_pen=Decimal("561.85"),
                ),
                DiagnosticAudit(
                    job_id="job-beta-0002",
                    merchant_id="merch-beta-02",
                    template_version="MASTER-AUDIT-2026-Q4",
                    automation_score=40,
                    maturity_level="NIVEL_1_PRESENCIA_INFORMAL",
                    checklist_json={"has_website": False},
                    missing_channels_json=["website"],
                    recommended_services_json=[],
                    partial_pen=Decimal("79.00"),
                    integral_pen=Decimal("67.15"),
                ),
            ]
        )
        db.commit()

    return alpha_slug, beta_slug


def test_cms_rbac_isolation_and_patch_revalidates_contract(v2_env, make_google_jwt):
    client = v2_env["client"]
    db_factory = v2_env["db_factory"]
    alpha_slug, beta_slug = _seed_merchant_card_and_audit(db_factory)

    owner_alpha_jwt = make_google_jwt(sub="sub-merch-01", email="titular@abarrotes.pe")
    admin_jwt = make_google_jwt(sub="sub-admin-01", email="admin@eolimpo.pe")
    seller_jwt = make_google_jwt(sub="sub-seller-01", email="seller1@eolimpo.pe")

    # Vendedor de campo no puede entrar al CMS administrativo -> 403
    assert (
        client.get("/api/v2/cms/cards", headers={"Authorization": f"Bearer {seller_jwt}"}).status_code
        == 403
    )

    # Titular Alpha solo ve su propia tarjeta
    alpha_list = client.get(
        "/api/v2/cms/cards", headers={"Authorization": f"Bearer {owner_alpha_jwt}"}
    )
    assert alpha_list.status_code == 200
    assert [c["slug"] for c in alpha_list.json()] == [alpha_slug]

    # Super Admin ve todas
    admin_list = client.get("/api/v2/cms/cards", headers={"Authorization": f"Bearer {admin_jwt}"})
    assert admin_list.status_code == 200
    assert {c["slug"] for c in admin_list.json()} == {alpha_slug, beta_slug}

    # Titular Alpha recibe 403 al intentar editar tarjeta, ver diagnóstico o vouchers de Beta
    assert (
        client.patch(
            f"/api/v2/cms/cards/{beta_slug}",
            headers={"Authorization": f"Bearer {owner_alpha_jwt}"},
            json={"business_name": "Hackeado"},
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/v2/cms/cards/{beta_slug}/diagnostic",
            headers={"Authorization": f"Bearer {owner_alpha_jwt}"},
        ).status_code
        == 403
    )
    assert (
        client.get(
            "/api/v2/cms/payments?merchant_id=merch-beta-02",
            headers={"Authorization": f"Bearer {owner_alpha_jwt}"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v2/payments/yape-plin/presign-voucher",
            headers={"Authorization": f"Bearer {owner_alpha_jwt}"},
            json={"merchant_id": "merch-beta-02", "mime_type": "image/jpeg", "size_bytes": 5000},
        ).status_code
        == 403
    )

    # Titular Alpha consulta su diagnóstico y actualiza catálogo/precios + visibilidad
    diag_resp = client.get(
        f"/api/v2/cms/cards/{alpha_slug}/diagnostic",
        headers={"Authorization": f"Bearer {owner_alpha_jwt}"},
    )
    assert diag_resp.status_code == 200
    assert diag_resp.json()["automation_score"] == 24
    assert diag_resp.json()["integral_pen"] == 561.85

    patch_resp = client.patch(
        f"/api/v2/cms/cards/{alpha_slug}",
        headers={"Authorization": f"Bearer {owner_alpha_jwt}"},
        json={
            "business_name": "Bodega Alpha Express",
            "visibility": "PUBLIC_PUBLISHED",
            "items": [
                {
                    "sku": "SKU-ARROZ-1",
                    "title": "Arroz Superior 5kg (Oferta)",
                    "kind": "PRODUCT",
                    "price_pen": 19.9,
                    "available": True,
                }
            ],
        },
    )
    assert patch_resp.status_code == 200
    patched = patch_resp.json()
    assert "raw_source_ref" not in patched["media"]
    assert patched["merchant"]["name"] == "Bodega Alpha Express"
    assert patched["items"][0]["price_pen"] == 19.9
    # Conserva el recorte real de producto en R2 público
    assert patched["items"][0]["is_real_product_crop"] is True
    assert patched["items"][0]["image_url"].endswith("crops/job-alpha_arroz.png")
    validate_against_schema(patched, "SmartCardAssetContract.v2.schema.json")


def test_voucher_presign_cms_review_and_duplicate_block_flow(v2_env, make_google_jwt):
    client = v2_env["client"]
    r2 = v2_env["r2"]
    db_factory = v2_env["db_factory"]
    _seed_merchant_card_and_audit(db_factory)

    owner_alpha_jwt = make_google_jwt(sub="sub-merch-01", email="titular@abarrotes.pe")

    # 1) Presign privado hacia vouchers/* (TTL <= 300s)
    presign = client.post(
        "/api/v2/payments/yape-plin/presign-voucher",
        headers={"Authorization": f"Bearer {owner_alpha_jwt}"},
        json={"merchant_id": "merch-alpha-01", "mime_type": "image/jpeg", "size_bytes": 24_000},
    )
    assert presign.status_code == 200
    p_data = presign.json()
    assert p_data["object_key"].startswith("vouchers/merch-alpha-01/")
    assert p_data["expires_in_seconds"] <= 300
    r2.put_private_bytes(p_data["object_key"], make_test_image_jpeg(400, 500), "image/jpeg")

    # 2) Submit voucher Yape -> PENDING_MANUAL_REVIEW
    sub1 = client.post(
        "/api/v2/payments/yape-plin/submit",
        headers={"Authorization": f"Bearer {owner_alpha_jwt}", "Idempotency-Key": "idem-cms-vp-01"},
        json={
            "merchant_id": "merch-alpha-01",
            "method": "YAPE",
            "amount_pen": 79.0,
            "currency": "PEN",
            "operation_code": "OP-777111",
            "operation_minute_utc": "2026-12-10T12:15",
            "receiver_identifier": "+51911000111",
            "voucher_object_key": p_data["object_key"],
        },
    )
    assert sub1.status_code == 201
    payment_id = sub1.json()["payment_id"]

    # 3) Bandeja CMS devuelve voucher_presigned_url temporal (<= 300s)
    cms_pay = client.get(
        "/api/v2/cms/payments?merchant_id=merch-alpha-01",
        headers={"Authorization": f"Bearer {owner_alpha_jwt}"},
    )
    assert cms_pay.status_code == 200
    rows = cms_pay.json()
    assert len(rows) == 1
    assert rows[0]["voucher_presigned_url"] is not None
    assert rows[0]["voucher_url_expires_in_seconds"] <= 300

    # 4) Aprobación manual -> VERIFIED_MANUAL_HASH
    verify = client.post(
        f"/api/v2/payments/{payment_id}/verify-manual",
        headers={"Authorization": f"Bearer {owner_alpha_jwt}"},
        json={"audit_notes": "Confirmado en Yape comercio"},
    )
    assert verify.status_code == 200
    assert verify.json()["status"] == "VERIFIED_MANUAL_HASH"

    # 5) Intento fraudulento reutilizando misma operación -> 409 DUPLICATE_VOUCHER_BLOCKED
    dup = client.post(
        "/api/v2/payments/yape-plin/submit",
        headers={"Authorization": f"Bearer {owner_alpha_jwt}", "Idempotency-Key": "idem-cms-vp-02"},
        json={
            "merchant_id": "merch-alpha-01",
            "method": "YAPE",
            "amount_pen": 79.0,
            "currency": "PEN",
            "operation_code": "op777111",
            "operation_minute_utc": "2026-12-10T12:15",
            "receiver_identifier": "+51911000111",
            "voucher_object_key": "vouchers/merch-alpha-01/reuse.jpg",
        },
    )
    assert dup.status_code == 409
    assert dup.json()["detail"]["status"] == "DUPLICATE_VOUCHER_BLOCKED"
