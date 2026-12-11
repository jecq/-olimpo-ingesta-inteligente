from __future__ import annotations

from cryptography.hazmat.primitives.asymmetric import rsa

from v2.tests.conftest import make_test_image_jpeg


def test_unauthenticated_requests_return_401(v2_env):
    client = v2_env["client"]
    assert client.get("/health").status_code == 200

    assert client.post(
        "/api/v2/intake/presign",
        json={"asset_type": "BUSINESS_CARD", "mime_type": "image/jpeg", "size_bytes": 1024},
    ).status_code == 401
    assert client.post(
        "/api/v2/intake/commit",
        headers={"Idempotency-Key": "idem-unauth-001"},
        json={"object_key": "raw/u/j.jpg", "asset_type": "BUSINESS_CARD"},
    ).status_code == 401
    assert client.get("/api/v2/intake/jobs/non-existent").status_code == 401
    assert client.post(
        "/api/v2/payments/verify-manual",
        json={"payment_id": "11111111-1111-1111-1111-111111111111"},
    ).status_code == 401


def test_invalid_signature_expired_and_unverified_google_jwt_return_401(v2_env, make_google_jwt):
    client = v2_env["client"]
    rogue_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    bad_sig_token = make_google_jwt(
        sub="sub-seller-01", email="seller1@eolimpo.pe", signing_key=rogue_key
    )
    expired_token = make_google_jwt(
        sub="sub-seller-01", email="seller1@eolimpo.pe", exp_delta_seconds=-60
    )
    unverified_email_token = make_google_jwt(
        sub="sub-seller-01", email="seller1@eolimpo.pe", email_verified=False
    )

    for token in (bad_sig_token, expired_token, unverified_email_token):
        resp = client.post(
            "/api/v2/intake/presign",
            headers={"Authorization": f"Bearer {token}"},
            json={"asset_type": "BUSINESS_CARD", "mime_type": "image/jpeg", "size_bytes": 1024},
        )
        assert resp.status_code == 401


def test_suspended_account_and_unauthorized_roles_return_403(v2_env, make_google_jwt):
    client = v2_env["client"]

    # Cuenta suspendida -> 403
    suspended_jwt = make_google_jwt(sub="sub-susp-01", email="suspended@eolimpo.pe")
    assert client.post(
        "/api/v2/intake/presign",
        headers={"Authorization": f"Bearer {suspended_jwt}"},
        json={"asset_type": "BUSINESS_CARD", "mime_type": "image/jpeg", "size_bytes": 1024},
    ).status_code == 403

    # COMERCIANTE_TITULAR no puede llamar presign ni commit -> 403
    merchant_jwt = make_google_jwt(sub="sub-merch-01", email="titular@abarrotes.pe")
    assert client.post(
        "/api/v2/intake/presign",
        headers={"Authorization": f"Bearer {merchant_jwt}"},
        json={"asset_type": "BUSINESS_CARD", "mime_type": "image/jpeg", "size_bytes": 1024},
    ).status_code == 403
    assert client.post(
        "/api/v2/intake/commit",
        headers={"Authorization": f"Bearer {merchant_jwt}", "Idempotency-Key": "idem-role-001"},
        json={"object_key": "raw/usr-merch-01/j.jpg", "asset_type": "BUSINESS_CARD"},
    ).status_code == 403

    # VENDEDOR_CAMPO no puede aprobar manualmente pagos -> 403
    seller_jwt = make_google_jwt(sub="sub-seller-01", email="seller1@eolimpo.pe")
    assert client.post(
        "/api/v2/payments/verify-manual",
        headers={"Authorization": f"Bearer {seller_jwt}"},
        json={"payment_id": "11111111-1111-1111-1111-111111111111"},
    ).status_code == 403


def test_whatsapp_prefilter_rejects_unlinked_sender_and_allows_linked_user(v2_env, make_google_jwt):
    client = v2_env["client"]
    remote_jwt = make_google_jwt(sub="sub-n8n-01", email="wa-bridge@eolimpo.pe")

    # Teléfono no vinculado -> 403 UNREGISTERED_SENDER con mensaje informativo
    deny_resp = client.post(
        "/api/v2/intake/whatsapp/prefilter",
        headers={"Authorization": f"Bearer {remote_jwt}"},
        json={"sender_whatsapp_e164": "+51999000111"},
    )
    assert deny_resp.status_code == 403
    detail = deny_resp.json()["detail"]
    assert detail["code"] == "UNREGISTERED_SENDER"
    assert "Google" in detail["message"]

    # En presign con canal WHATSAPP_VERIFIED y remitente no vinculado -> 403 sin emitir URL
    presign_deny = client.post(
        "/api/v2/intake/presign",
        headers={"Authorization": f"Bearer {remote_jwt}"},
        json={
            "asset_type": "BUSINESS_CARD",
            "mime_type": "image/jpeg",
            "size_bytes": 1024,
            "channel": "WHATSAPP_VERIFIED",
            "sender_whatsapp_e164": "+51999000111",
        },
    )
    assert presign_deny.status_code == 403

    # Teléfono vinculado y ACTIVE -> 200 ALLOWED
    allow_resp = client.post(
        "/api/v2/intake/whatsapp/prefilter",
        headers={"Authorization": f"Bearer {remote_jwt}"},
        json={"sender_whatsapp_e164": "+51911222333"},
    )
    assert allow_resp.status_code == 200
    assert allow_resp.json()["status"] == "ALLOWED"


def test_job_ownership_rbac_allows_owner_zone_supervisor_and_admin_only(v2_env, make_google_jwt):
    client = v2_env["client"]
    r2 = v2_env["r2"]

    seller_jwt = make_google_jwt(sub="sub-seller-01", email="seller1@eolimpo.pe")
    other_seller_jwt = make_google_jwt(sub="sub-seller-02", email="seller2@eolimpo.pe")
    sup_jwt = make_google_jwt(sub="sub-sup-01", email="sup.surco@eolimpo.pe")
    admin_jwt = make_google_jwt(sub="sub-admin-01", email="admin@eolimpo.pe")

    presign = client.post(
        "/api/v2/intake/presign",
        headers={"Authorization": f"Bearer {seller_jwt}"},
        json={"asset_type": "BUSINESS_CARD", "mime_type": "image/jpeg", "size_bytes": 2048},
    )
    assert presign.status_code == 200
    body = presign.json()
    r2.put_private_bytes(body["object_key"], make_test_image_jpeg(), "image/jpeg")

    commit = client.post(
        "/api/v2/intake/commit",
        headers={"Authorization": f"Bearer {seller_jwt}", "Idempotency-Key": "idem-own-0001"},
        json={"job_id": body["job_id"], "object_key": body["object_key"], "asset_type": "BUSINESS_CARD"},
    )
    assert commit.status_code == 202
    job_id = commit.json()["job_id"]

    # Propietario, supervisor de LIM-SURCO y SUPER_ADMIN -> 200
    assert client.get(
        f"/api/v2/intake/jobs/{job_id}", headers={"Authorization": f"Bearer {seller_jwt}"}
    ).status_code == 200
    assert client.get(
        f"/api/v2/intake/jobs/{job_id}", headers={"Authorization": f"Bearer {sup_jwt}"}
    ).status_code == 200
    assert client.get(
        f"/api/v2/intake/jobs/{job_id}", headers={"Authorization": f"Bearer {admin_jwt}"}
    ).status_code == 200

    # Otro vendedor de otra zona -> 403
    assert client.get(
        f"/api/v2/intake/jobs/{job_id}", headers={"Authorization": f"Bearer {other_seller_jwt}"}
    ).status_code == 403


def test_super_admin_can_presign_and_commit_intake(v2_env, make_google_jwt):
    client = v2_env["client"]
    r2 = v2_env["r2"]
    admin_jwt = make_google_jwt(sub="sub-admin-01", email="admin@eolimpo.pe")

    presign = client.post(
        "/api/v2/intake/presign",
        headers={"Authorization": f"Bearer {admin_jwt}"},
        json={"asset_type": "BUSINESS_CARD", "mime_type": "image/jpeg", "size_bytes": 2048},
    )
    assert presign.status_code == 200
    body = presign.json()
    r2.put_private_bytes(body["object_key"], make_test_image_jpeg(), "image/jpeg")

    commit = client.post(
        "/api/v2/intake/commit",
        headers={"Authorization": f"Bearer {admin_jwt}", "Idempotency-Key": "idem-admin-0001"},
        json={"job_id": body["job_id"], "object_key": body["object_key"], "asset_type": "BUSINESS_CARD"},
    )
    assert commit.status_code == 202
    assert commit.json()["status"] == "QUEUED"
