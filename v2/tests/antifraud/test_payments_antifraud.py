from __future__ import annotations

import hashlib
import hmac
import json

from v2.tests.conftest import TEST_CULQI_SECRET, validate_against_schema


def _sign_culqi(raw_bytes: bytes, secret: str = TEST_CULQI_SECRET) -> str:
    return hmac.new(secret.encode("utf-8"), raw_bytes, hashlib.sha256).hexdigest()


def test_culqi_webhook_hmac_validation_and_idempotency(v2_env):
    client = v2_env["client"]
    payload = {
        "culqi_event_id": "evt_culqi_0001",
        "event_type": "charge.succeeded",
        "idempotency_key": "idem-culqi-0001",
        "merchant_id": "merch-alpha-01",
        "amount_pen": 199.00,
        "currency": "PEN",
    }
    raw_body = json.dumps(payload).encode("utf-8")

    # Firma ausente o inválida -> 401
    assert client.post("/api/v2/payments/culqi/webhook", content=raw_body).status_code == 401
    assert (
        client.post(
            "/api/v2/payments/culqi/webhook",
            content=raw_body,
            headers={"X-Culqi-Signature": "bad_signature"},
        ).status_code
        == 401
    )

    # Firma HMAC válida -> VERIFIED_AUTOMATIC + esquema PaymentVerification.v1
    sig = _sign_culqi(raw_body)
    ok_resp = client.post(
        "/api/v2/payments/culqi/webhook",
        content=raw_body,
        headers={"X-Culqi-Signature": f"sha256={sig}", "Content-Type": "application/json"},
    )
    assert ok_resp.status_code == 200
    body = ok_resp.json()
    assert body["status"] == "VERIFIED_AUTOMATIC"
    assert body["culqi_event_id"] == "evt_culqi_0001"
    validate_against_schema(body, "PaymentVerification.v1.schema.json")

    # Reenvío del mismo evento Culqi -> idempotente (mismo payment_id)
    replay = client.post(
        "/api/v2/payments/culqi/webhook",
        content=raw_body,
        headers={"X-Culqi-Signature": sig, "Content-Type": "application/json"},
    )
    assert replay.status_code == 200
    assert replay.json()["payment_id"] == body["payment_id"]


def test_yape_plin_duplicate_hash_blocked_and_manual_approval_rbac(v2_env, make_google_jwt):
    client = v2_env["client"]
    seller_jwt = make_google_jwt(sub="sub-seller-01", email="seller1@eolimpo.pe")
    owner_jwt = make_google_jwt(sub="sub-merch-01", email="titular@abarrotes.pe")
    other_owner_jwt = make_google_jwt(sub="sub-merch-02", email="otro.titular@gastro.pe")

    # Voucher fuera de prefijo privado vouchers/* -> rechazado 400
    bad_bucket = client.post(
        "/api/v2/payments/yape-plin/submit",
        headers={"Authorization": f"Bearer {seller_jwt}", "Idempotency-Key": "idem-yape-badbucket"},
        json={
            "merchant_id": "merch-alpha-01",
            "method": "YAPE",
            "amount_pen": 89.50,
            "currency": "PEN",
            "operation_code": "OP-998877",
            "operation_minute_utc": "2026-12-10T10:15",
            "receiver_identifier": "+51999111222",
            "voucher_object_key": "cards/public-bad.jpg",
        },
    )
    assert bad_bucket.status_code == 400

    # Primer envío Yape válido -> PENDING_MANUAL_REVIEW (nunca auto-aprobado)
    submit_1 = client.post(
        "/api/v2/payments/yape-plin/submit",
        headers={"Authorization": f"Bearer {seller_jwt}", "Idempotency-Key": "idem-yape-0001"},
        json={
            "merchant_id": "merch-alpha-01",
            "method": "YAPE",
            "amount_pen": 89.50,
            "currency": "PEN",
            "operation_code": "OP 998877",
            "operation_minute_utc": "2026-12-10T10:15",
            "receiver_identifier": "+51 999 111 222",
            "voucher_object_key": "vouchers/merch-alpha-01/v1.jpg",
        },
    )
    assert submit_1.status_code == 201
    p1 = submit_1.json()
    assert p1["status"] == "PENDING_MANUAL_REVIEW"
    validate_against_schema(p1, "PaymentVerification.v1.schema.json")

    # Segundo envío con otro Idempotency-Key y otro voucher pero misma operación Yape -> DUPLICATE_VOUCHER_BLOCKED
    submit_fraud = client.post(
        "/api/v2/payments/yape-plin/submit",
        headers={"Authorization": f"Bearer {seller_jwt}", "Idempotency-Key": "idem-yape-fraud-0002"},
        json={
            "merchant_id": "merch-alpha-01",
            "method": "YAPE",
            "amount_pen": 89.5,
            "currency": "PEN",
            "operation_code": "op998877",
            "operation_minute_utc": "2026-12-10T10:15",
            "receiver_identifier": "+51999111222",
            "voucher_object_key": "vouchers/merch-alpha-01/v2-reused.jpg",
        },
    )
    assert submit_fraud.status_code == 409
    assert submit_fraud.json()["detail"]["status"] == "DUPLICATE_VOUCHER_BLOCKED"

    # Titular de otro comercio no puede aprobar -> 403
    assert (
        client.post(
            f"/api/v2/payments/{p1['payment_id']}/verify-manual",
            headers={"Authorization": f"Bearer {other_owner_jwt}"},
            json={"audit_notes": "Intento cruzado"},
        ).status_code
        == 403
    )

    # Titular del comercio propietario aprueba -> VERIFIED_MANUAL_HASH con bitácora completa
    approve = client.post(
        f"/api/v2/payments/{p1['payment_id']}/verify-manual",
        headers={"Authorization": f"Bearer {owner_jwt}"},
        json={"audit_notes": "Verificado en app Yape del negocio."},
    )
    assert approve.status_code == 200
    approved_body = approve.json()
    assert approved_body["status"] == "VERIFIED_MANUAL_HASH"
    assert approved_body["approved_by_user_id"] == "usr-merch-01"
    assert approved_body["approved_at_utc"] is not None
    validate_against_schema(approved_body, "PaymentVerification.v1.schema.json")
