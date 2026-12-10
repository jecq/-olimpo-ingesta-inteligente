from __future__ import annotations

import io

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from v2.workers.tasks import execute_intake_job
from v2.workers.triage.classifier import (
    AuditEvidenceFlags,
    TriageExtractionResult,
    TriageItemCandidate,
)
from v2.workers.vision.pipeline import process_adaptive_asset


class CountingTriageClassifier:
    """Clasificador de triaje stub que cuenta llamadas para validar ahorro de tokens."""

    def __init__(self, result: TriageExtractionResult) -> None:
        self.result = result
        self.calls = 0

    def classify_image(self, *, image_jpeg_bytes: bytes, asset_type: str, zone_id=None):
        self.calls += 1
        assert len(image_jpeg_bytes) > 200
        return self.result

    def classify_catalog_text(self, *, catalog_excerpt: str, items_count: int, zone_id=None):
        self.calls += 1
        return self.result


def _create_blurry_jpeg() -> bytes:
    img = Image.new("RGB", (600, 400), (210, 210, 210))
    draw = ImageDraw.Draw(img)
    draw.rectangle((100, 100, 500, 300), fill=(185, 185, 185))
    blurred = img.filter(ImageFilter.GaussianBlur(radius=14))
    buf = io.BytesIO()
    blurred.save(buf, format="JPEG", quality=85)
    return buf.getvalue()


def _create_vertical_card_on_desk_jpeg() -> bytes:
    # Lienzo 1000x1200 con tarjeta vertical clara (600x900) sobre mesa gris oscura
    canvas = np.full((1200, 1000, 3), (45, 50, 60), dtype=np.uint8)
    cv2.rectangle(canvas, (200, 150), (800, 1050), (248, 248, 248), -1)
    cv2.rectangle(canvas, (200, 150), (800, 1050), (20, 20, 20), 6)
    cv2.putText(canvas, "SALON BELLA", (260, 280), cv2.FONT_HERSHEY_SIMPLEX, 1.3, (150, 20, 90), 3)
    cv2.rectangle(canvas, (280, 420), (720, 720), (20, 140, 210), -1)
    ok, enc = cv2.imencode(".jpg", canvas, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
    assert ok
    return enc.tobytes()


def _create_card_with_real_product_and_pure_text_jpeg() -> bytes:
    # Tarjeta 1000x600: mitad izquierda = bloque de texto negro puro; mitad derecha = foto producto colorida
    canvas = np.full((600, 1000, 3), (250, 250, 250), dtype=np.uint8)
    # Mitad izquierda [100..500 y, 60..460 x]: líneas de texto negro puro sobre fondo blanco
    for row in range(6):
        y = 110 + row * 48
        cv2.putText(
            canvas,
            f"SERVICIO DE DELIVERY RAPIDO {row + 1}",
            (70, y),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (15, 15, 15),
            2,
        )
    # Mitad derecha [100..500 y, 540..920 x]: ilustración/foto colorida de producto
    cv2.rectangle(canvas, (550, 110), (910, 490), (25, 120, 230), -1)
    cv2.circle(canvas, (730, 300), 110, (16, 185, 129), -1)
    cv2.circle(canvas, (730, 300), 55, (245, 158, 11), -1)
    ok, enc = cv2.imencode(".jpg", canvas, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
    assert ok
    return enc.tobytes()


def test_blurry_image_rejected_before_gemini_with_zero_token_spend(v2_env, make_google_jwt):
    client = v2_env["client"]
    r2 = v2_env["r2"]
    db_factory = v2_env["db_factory"]
    seller_jwt = make_google_jwt(sub="sub-seller-01", email="seller1@eolimpo.pe")

    obj_key = "raw/usr-seller-01/blurry-01.jpg"
    r2.put_private_bytes(obj_key, _create_blurry_jpeg(), "image/jpeg")
    commit = client.post(
        "/api/v2/intake/commit",
        headers={"Authorization": f"Bearer {seller_jwt}", "Idempotency-Key": "idem-p2-blur-001"},
        json={"object_key": obj_key, "asset_type": "BUSINESS_CARD"},
    ).json()

    classifier = CountingTriageClassifier(
        TriageExtractionResult(triage_decision="ADMITTED", business_name="Ignored")
    )
    with db_factory() as db:
        job = execute_intake_job(
            commit["job_id"],
            db=db,
            r2=r2,
            extractor=classifier,
            settings=v2_env["settings"],
        )
        assert job.status == "REJECTED_UNREADABLE"
        assert job.rejection_reason is not None
        assert classifier.calls == 0
        assert len(r2.public_objects) == 0


def test_wedding_invitation_spam_rejected_out_of_scope_without_public_r2(v2_env, make_google_jwt):
    client = v2_env["client"]
    r2 = v2_env["r2"]
    db_factory = v2_env["db_factory"]
    seller_jwt = make_google_jwt(sub="sub-seller-01", email="seller1@eolimpo.pe")

    # Imagen nítida pero de invitación social (no comercio/servicio)
    obj_key = "raw/usr-seller-01/boda-01.jpg"
    r2.put_private_bytes(obj_key, _create_card_with_real_product_and_pure_text_jpeg(), "image/jpeg")
    commit = client.post(
        "/api/v2/intake/commit",
        headers={"Authorization": f"Bearer {seller_jwt}", "Idempotency-Key": "idem-p2-spam-001"},
        json={"object_key": obj_key, "asset_type": "BROCHURE_FLYER"},
    ).json()

    classifier = CountingTriageClassifier(
        TriageExtractionResult(
            triage_decision="REJECTED_OUT_OF_SCOPE",
            rejection_reason="Invitación matrimonial social sin actividad comercial ni de servicios.",
        )
    )
    with db_factory() as db:
        job = execute_intake_job(
            commit["job_id"],
            db=db,
            r2=r2,
            extractor=classifier,
            settings=v2_env["settings"],
        )
        assert job.status == "REJECTED_OUT_OF_SCOPE"
        assert "matrimonial" in (job.rejection_reason or "").lower()
        assert classifier.calls == 1
        assert len(r2.public_objects) == 0


def test_vertical_card_and_free_photo_preserve_geometry_and_block_pure_text_crops(
    v2_env, make_google_jwt
):
    client = v2_env["client"]
    r2 = v2_env["r2"]
    db_factory = v2_env["db_factory"]
    seller_jwt = make_google_jwt(sub="sub-seller-01", email="seller1@eolimpo.pe")

    # 1) Tarjeta vertical conserva altura > ancho sin deformación 1.6:1
    vert_res = process_adaptive_asset(
        _create_vertical_card_on_desk_jpeg(),
        requested_asset_type="BUSINESS_CARD",
    )
    assert vert_res.asset_format == "BUSINESS_CARD_VERTICAL"
    assert vert_res.height > vert_res.width

    # 2) FREE_PHOTO jamás ejecuta homografía de tarjeta
    free_res = process_adaptive_asset(
        _create_vertical_card_on_desk_jpeg(),
        requested_asset_type="FREE_PHOTO",
    )
    assert free_res.asset_format == "FREE_PHOTO"
    assert free_res.perspective_corrected is False
    assert (free_res.width, free_res.height) == (1000, 1200)

    # 3) Guardia anti-recorte de texto puro en crops/* mientras sí recorta producto colorido
    obj_key = "raw/usr-seller-01/mix-01.jpg"
    r2.put_private_bytes(obj_key, _create_card_with_real_product_and_pure_text_jpeg(), "image/jpeg")
    commit = client.post(
        "/api/v2/intake/commit",
        headers={"Authorization": f"Bearer {seller_jwt}", "Idempotency-Key": "idem-p2-crop-001"},
        json={"object_key": obj_key, "asset_type": "BROCHURE_FLYER"},
    ).json()

    classifier = CountingTriageClassifier(
        TriageExtractionResult(
            triage_decision="ADMITTED",
            domain_category="HYBRID_COMMERCE_SERVICE",
            target_vertical="OptiGastro",
            confidence_score=0.95,
            business_name="Marisquería El Puerto",
            whatsapp_e164="+51987654321",
            audit_evidence=AuditEvidenceFlags(has_whatsapp=True),
            items=[
                TriageItemCandidate(
                    sku="TXT-ONLY-01",
                    title="Texto de Delivery",
                    kind="SERVICE",
                    price_pen=10.0,
                    is_real_product_crop=True,  # incluso si el LLM lo marca True, la visión debe bloquearlo
                    bbox=[150, 60, 480, 460],
                ),
                TriageItemCandidate(
                    sku="PROD-REAL-02",
                    title="Combo Familiar",
                    kind="PRODUCT",
                    price_pen=45.0,
                    is_real_product_crop=True,
                    bbox=[180, 550, 820, 910],
                ),
            ],
        )
    )

    with db_factory() as db:
        job = execute_intake_job(
            commit["job_id"],
            db=db,
            r2=r2,
            extractor=classifier,
            settings=v2_env["settings"],
        )
        assert job.status == "COMPLETED"
        contract = job.result_payload["smart_card_contract"]
        items_by_sku = {item["sku"]: item for item in contract["items"]}

        assert items_by_sku["TXT-ONLY-01"]["is_real_product_crop"] is False
        assert items_by_sku["TXT-ONLY-01"]["image_url"] is None
        assert items_by_sku["PROD-REAL-02"]["is_real_product_crop"] is True
        assert items_by_sku["PROD-REAL-02"]["image_url"].endswith(
            f"crops/{commit['job_id']}_PROD-REAL-02.png"
        )
        assert f"crops/{commit['job_id']}_TXT-ONLY-01.png" not in r2.public_objects
        assert f"crops/{commit['job_id']}_PROD-REAL-02.png" in r2.public_objects
