from __future__ import annotations

import io
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api.routes import get_card_extractor
from app.config import Settings, get_settings
from app.db.database import Base, get_db
from app.main import create_app
from app.schemas import (
    ClassificationResult,
    GeminiExtractionPayload,
    GeminiHotspot,
    GeminiProductDetected,
    MerchantProfile,
    SocialMediaLinks,
)
from app.services.vision import (
    decode_with_exif_normalization,
    preprocess_card,
    rotate_bbox_clockwise,
)


def _create_synthetic_business_card_jpeg() -> bytes:
    """Genera una imagen sintética con una tarjeta inclinada sobre fondo oscuro para probar OpenCV."""
    canvas = np.full((720, 1080, 3), (30, 35, 45), dtype=np.uint8)

    # Polígono ligeramente en perspectiva representando una tarjeta blanca
    card_pts = np.array([[140, 110], [930, 140], [900, 610], [110, 580]], dtype=np.int32)
    cv2.fillConvexPoly(canvas, card_pts, (245, 247, 250))
    cv2.polylines(canvas, [card_pts], isClosed=True, color=(15, 23, 42), thickness=4)

    # Elementos visuales dentro de la tarjeta (logo, bloques de texto y 2 productos)
    cv2.rectangle(canvas, (190, 170), (500, 240), (37, 99, 235), -1)
    cv2.putText(canvas, "BOTICA SANTA ROSA", (200, 218), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
    cv2.putText(canvas, "WhatsApp: 987 111 222", (200, 320), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (15, 23, 42), 2)
    cv2.rectangle(canvas, (560, 290), (720, 520), (16, 185, 129), -1)
    cv2.rectangle(canvas, (740, 290), (880, 520), (245, 158, 11), -1)

    ok, encoded = cv2.imencode(".jpg", canvas, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
    assert ok
    return encoded.tobytes()


class FakeGeminiExtractor:
    """Extractor determinístico para pruebas unitarias sin llamadas externas a red."""

    def extract(self, image_jpeg_bytes: bytes):
        assert len(image_jpeg_bytes) > 500
        payload = GeminiExtractionPayload(
            merchant_profile=MerchantProfile(
                commercial_name="Botica Santa Rosa",
                legal_name="BOTICA SANTA ROSA S.A.C.",
                ruc="20554433221",
                tagline="Medicamentos genéricos y de marca las 24 horas",
                phone="987 111 222",
                whatsapp="987 111 222",
                email="contacto@boticasantarosa.pe",
                address="Jr. Unión 350, Miraflores, Lima",
                website=None,
                has_ecommerce_signal=False,
                social_media=SocialMediaLinks(
                    facebook="fb.com/BoticaSantaRosa",
                    instagram=None,
                    tiktok=None,
                ),
            ),
            classification=ClassificationResult(
                sector="Salud y Bienestar",
                category="Botica y Farmacia",
                subcategory="Botica Comunitaria 24h",
                target_saas="OptiSalud",
                confidence_score=0.96,
                reasoning="Botica con venta de medicamentos y delivery farmacéutico.",
            ),
            products_detected=[
                GeminiProductDetected(
                    name="Kit Vitamina C + Zinc",
                    description="Suplemento efervescente x 20 tabletas",
                    price_pen=32.50,
                    category_tag="Vitaminas",
                    bbox=[420, 560, 820, 740],
                ),
                GeminiProductDetected(
                    name="Alcohol Medicinal 96° 1L",
                    description="Presentación familiar sellada",
                    price_pen=14.90,
                    category_tag="Botiquín",
                    bbox=[420, 760, 820, 930],
                ),
            ],
            interactive_hotspots=[
                GeminiHotspot(
                    label="WhatsApp Farmacia",
                    type="whatsapp",
                    bbox=[400, 80, 520, 480],
                    raw_value="987 111 222",
                ),
                GeminiHotspot(
                    label="Kit Vitamina C + Zinc",
                    type="product",
                    bbox=[420, 560, 820, 740],
                    raw_value="Kit Vitamina C + Zinc",
                    product_index=0,
                ),
            ],
        )
        return payload, "gemini-2.5-flash (unit-test-mock)"


@pytest.fixture()
def client(tmp_path: Path):
    base_dir = Path(__file__).resolve().parent.parent
    test_db_path = tmp_path / "test_olimpo.db"
    test_static_dir = tmp_path / "static"

    test_settings = Settings(
        gemini_api_key="test-key",
        gemini_model="gemini-2.5-flash",
        allow_demo_fallback=False,
        database_url=f"sqlite:///{test_db_path.as_posix()}",
        taxonomy_path=str(base_dir / "taxonomy.json"),
        tarifario_path=str(base_dir / "tarifario.json"),
        static_dir=str(test_static_dir),
    )

    test_engine = create_engine(
        test_settings.database_url,
        connect_args={"check_same_thread": False},
        future=True,
    )
    TestingSessionLocal = sessionmaker(bind=test_engine, autocommit=False, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(bind=test_engine)

    app = create_app()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_card_extractor] = lambda: FakeGeminiExtractor()

    with TestClient(app) as test_client:
        yield test_client, test_settings

    Base.metadata.drop_all(bind=test_engine)
    test_engine.dispose()


def test_health_endpoint(client):
    test_client, _ = client
    resp = test_client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["taxonomy_verticals"] == 8
    assert body["tarifario_currency"] == "PEN"


def test_ingest_card_end_to_end_and_retrieve_and_provision(client):
    test_client, test_settings = client
    card_jpeg = _create_synthetic_business_card_jpeg()

    resp = test_client.post(
        "/api/v1/ingest/card",
        files={"file": ("tarjeta_botica.jpg", card_jpeg, "image/jpeg")},
        data={
            "seller_id": "VEND-LIM-042",
            "zone": "Miraflores Sur",
            "lat": "-12.1211",
            "lng": "-77.0297",
        },
    )

    assert resp.status_code == 201, resp.text
    data = resp.json()

    ingestion_id = data["ingestion_id"]
    assert data["merchant_profile"]["commercial_name"] == "Botica Santa Rosa"
    assert data["classification"]["target_saas"] == "OptiSalud"
    assert data["capture_metadata"]["seller_id"] == "VEND-LIM-042"
    assert data["capture_metadata"]["zone"] == "Miraflores Sur"

    # Verifica OpenCV rectificación (>= 1400px), denoise y guardado físico en /static/cards/
    assert data["vision_info"]["perspective_corrected"] is True
    assert data["vision_info"]["rectified_width"] >= 1400
    assert "bilateral_denoise" in data["vision_info"]["enhancements_applied"]
    assert data["card_image_url"] == f"/static/cards/{ingestion_id}.jpg"
    assert (test_settings.cards_dir / f"{ingestion_id}.jpg").exists()

    # Verifica recortes de productos en PNG sin pérdida en /static/crops/
    assert len(data["products_detected"]) == 2
    for prod in data["products_detected"]:
        assert prod["sku_code"].startswith("SKU-")
        assert prod["crop_url"].startswith("/static/crops/")
        assert prod["crop_url"].endswith(".png")
        crop_filename = prod["crop_url"].split("/")[-1]
        assert (test_settings.crops_dir / crop_filename).exists()

    # Verifica hotspots y URLs autogeneradas (y auto-enlace del segundo producto)
    hotspots = data["interactive_hotspots"]
    assert len(hotspots) >= 3
    wa_hs = next(h for h in hotspots if h["type"] == "whatsapp")
    assert wa_hs["action_url"].startswith("https://wa.me/51987111222")

    # Verifica auditoría de brechas digitales y cotización PEN
    audit = data["digital_gaps_audit"]
    assert audit["present_assets"] == ["facebook"]
    assert set(audit["missing_assets"]) == {"website", "ecommerce", "instagram", "tiktok"}
    assert audit["recommended_option"] == "integral"
    assert audit["integral_package"]["setup_pen"] == 1290.0
    assert audit["partial_quote_total_setup_pen"] > 0

    # Verifica persistencia vía GET /api/v1/cards/{ingestion_id}
    get_resp = test_client.get(f"/api/v1/cards/{ingestion_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["ingestion_id"] == ingestion_id

    # Verifica contrato simulado POST /api/v1/provision/preview
    prov_resp = test_client.post(
        "/api/v1/provision/preview",
        json={"ingestion_id": ingestion_id, "selected_quote_mode": "integral"},
    )
    assert prov_resp.status_code == 200
    prov_data = prov_resp.json()
    assert prov_data["simulation_mode"] is True
    assert prov_data["target_saas"] == "OptiSalud"
    assert "optisalud" in prov_data["webhook_target_pattern"]
    assert prov_data["payload"]["catalog_seed"]["skus_count"] == 2


def test_ingest_rejects_non_image_file(client):
    test_client, _ = client
    resp = test_client.post(
        "/api/v1/ingest/card",
        files={"file": ("notas.txt", b"hola esto no es una imagen", "text/plain")},
    )
    assert resp.status_code == 400
    assert "Formato de archivo no soportado" in resp.json()["detail"]


def test_get_card_not_found_returns_404(client):
    test_client, _ = client
    resp = test_client.get("/api/v1/cards/non-existent-id")
    assert resp.status_code == 404


def test_exif_orientation_normalization_applies_real_pixel_rotation():
    """Verifica que EXIF Orientation=6 (90° CW) y Orientation=3 (180°) roten los píxeles reales."""
    # Imagen base 300x500 con esquina superior izquierda azul y esquina inferior derecha roja
    rgb = np.full((300, 500, 3), 240, dtype=np.uint8)
    rgb[0:60, 0:80] = (0, 0, 255)  # rojo en RGB -> azul en BGR
    rgb[240:300, 420:500] = (255, 0, 0)  # azul en RGB -> rojo en BGR

    # 1) EXIF Orientation = 6 (rotación 90° horario -> 500x300 pasa a 300x500)
    pil_img = Image.fromarray(rgb)
    exif = pil_img.getexif()
    exif[274] = 6
    buf_90 = io.BytesIO()
    pil_img.save(buf_90, format="JPEG", exif=exif.tobytes(), quality=95)

    bgr_90, applied_90 = decode_with_exif_normalization(buf_90.getvalue())
    assert applied_90 is True
    assert bgr_90.shape[0] == 500 and bgr_90.shape[1] == 300

    # 2) EXIF Orientation = 3 (rotación 180° -> marca azul superior izquierda pasa a inferior derecha)
    exif_180 = pil_img.getexif()
    exif_180[274] = 3
    buf_180 = io.BytesIO()
    pil_img.save(buf_180, format="JPEG", exif=exif_180.tobytes(), quality=95)

    bgr_180, applied_180 = decode_with_exif_normalization(buf_180.getvalue())
    assert applied_180 is True
    assert bgr_180.shape[0] == 300 and bgr_180.shape[1] == 500
    # En BGR, la marca (0,0,255) RGB tiene B=255; tras 180° debe quedar en esquina inferior derecha
    bottom_right_pixel = bgr_180[270, 460]
    assert int(bottom_right_pixel[0]) > 200 and int(bottom_right_pixel[2]) < 50


def test_crop_minimizes_light_desk_background_and_safe_fallback():
    """Verifica recorte fiable de tarjeta clara sobre mesa gris y fallback seguro sin tarjeta."""
    # Foto vertical estilo celular (900x1400) con mesa gris claro y tarjeta blanca centrada
    desk = np.full((1400, 900, 3), (175, 178, 180), dtype=np.uint8)
    # Distractor oscuro en la parte inferior (borde de mesa / ropa)
    cv2.rectangle(desk, (0, 1220), (900, 1400), (60, 58, 55), -1)

    # Tarjeta blanca centrada (540x330 -> ratio ~1.63) con texto/bloques internos
    cv2.rectangle(desk, (180, 510), (720, 840), (248, 248, 248), -1)
    cv2.rectangle(desk, (210, 545), (420, 610), (140, 40, 110), -1)
    cv2.putText(desk, "UNIFORMES PERU", (215, 680), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (30, 30, 30), 2)
    cv2.putText(desk, "WhatsApp 932 139 556", (215, 740), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (20, 120, 40), 2)
    cv2.rectangle(desk, (470, 660), (690, 810), (50, 80, 160), -1)

    ok, enc = cv2.imencode(".jpg", desk, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
    assert ok

    prepared = preprocess_card(enc.tobytes(), enable_superres=False)
    assert prepared.info.perspective_corrected is True
    # Tras recorte limpio de tarjeta y upscale mínimo a 1400px, conserva proporción horizontal de tarjeta (~1.6)
    assert prepared.info.rectified_width >= 1400
    assert prepared.info.rectified_width > prepared.info.rectified_height
    assert (prepared.info.rectified_width / prepared.info.rectified_height) > 1.35
    assert "lanczos4_upscale" in prepared.info.enhancements_applied
    assert "bilateral_denoise" in prepared.info.enhancements_applied

    # Fallback seguro: imagen gris uniforme sin tarjeta -> no debe fallar ni corromper dimensiones
    blank = np.full((600, 800, 3), (185, 185, 185), dtype=np.uint8)
    ok_blank, enc_blank = cv2.imencode(".jpg", blank)
    assert ok_blank
    fallback_res = preprocess_card(enc_blank.tobytes(), enable_superres=False)
    assert fallback_res.info.perspective_corrected is False
    assert fallback_res.info.rectified_width == 800
    assert fallback_res.info.rectified_height == 600


def test_reading_orientation_rotation_updates_saved_card_and_bboxes(client):
    """Verifica que si Gemini reporta rotación 180°, imagen guardada y bboxes se corrijan sincronizados."""
    test_client, test_settings = client

    assert rotate_bbox_clockwise([100, 200, 300, 500], 90) == [200, 700, 500, 900]
    assert rotate_bbox_clockwise([100, 200, 300, 500], 180) == [700, 500, 900, 800]
    assert rotate_bbox_clockwise([100, 200, 300, 500], 270) == [500, 100, 800, 300]

    class UpsideDownExtractor(FakeGeminiExtractor):
        def extract(self, image_jpeg_bytes: bytes):
            payload, engine = super().extract(image_jpeg_bytes)
            payload.clockwise_rotation_needed = 180
            payload.interactive_hotspots = [
                GeminiHotspot(
                    label="WhatsApp Farmacia",
                    type="whatsapp",
                    bbox=[100, 150, 250, 450],
                    raw_value="987 111 222",
                )
            ]
            payload.products_detected = [
                GeminiProductDetected(
                    name="Kit Vitamina C",
                    price_pen=32.5,
                    bbox=[200, 600, 450, 850],
                )
            ]
            return payload, engine

    test_client.app.dependency_overrides[get_card_extractor] = lambda: UpsideDownExtractor()

    card_jpeg = _create_synthetic_business_card_jpeg()
    resp = test_client.post(
        "/api/v1/ingest/card",
        files={"file": ("tarjeta_invertida.jpg", card_jpeg, "image/jpeg")},
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()

    assert data["vision_info"]["rotation_applied_degrees"] == 180
    assert "reading_orientation_rotated_180deg_cw" in data["vision_info"]["enhancements_applied"]

    # Bboxes deben quedar rotados 180°: [100, 150, 250, 450] -> [750, 550, 900, 850]
    wa_hs = next(h for h in data["interactive_hotspots"] if h["type"] == "whatsapp")
    assert wa_hs["bbox"] == [750, 550, 900, 850]

    # Producto: [200, 600, 450, 850] -> [550, 150, 800, 400]
    prod = data["products_detected"][0]
    assert prod["bbox"] == [550, 150, 800, 400]
    assert (test_settings.cards_dir / f"{data['ingestion_id']}.jpg").exists()


def test_gemini_response_schema_compiles_with_google_genai_sdk():
    """Garantiza que GeminiExtractionPayload sea 100% aceptado por google-genai types.Schema."""
    from google.genai import _transformers as genai_transformers

    compiled = genai_transformers.t_schema(None, GeminiExtractionPayload)
    assert compiled is not None
    assert "clockwise_rotation_needed" in (compiled.properties or {})


def test_narrow_sku_crop_adds_context_padding_without_halos():
    """Verifica que recortes angostos/pequeños reciban margen de contexto y salida PNG limpia."""
    from app.services.vision import extract_normalized_crop_png

    canvas = np.full((800, 1400, 3), (240, 240, 240), dtype=np.uint8)
    # Bloque angosto simulando una línea de texto de servicio/producto (60px alto x 220px ancho)
    cv2.rectangle(canvas, (300, 350), (520, 410), (40, 40, 120), -1)
    # Coordenadas normalizadas aproximadas: y=[438..512], x=[214..371]
    png_bytes = extract_normalized_crop_png(canvas, [438, 214, 512, 371])
    assert png_bytes is not None

    decoded = cv2.imdecode(np.frombuffer(png_bytes, dtype=np.uint8), cv2.IMREAD_COLOR)
    assert decoded is not None
    # Debe incluir el margen contextual adicional por encima de los 60px originales
    assert decoded.shape[0] > 76
    assert decoded.shape[1] > 235


def test_production_settings_cors_postgres_and_storage_abstraction(monkeypatch, tmp_path: Path):
    """Verifica ALLOWED_ORIGINS, normalización PostgreSQL y backends R2/Supabase en MediaStorageService."""
    from app.services.storage import MediaStorageService

    prod_settings = Settings(
        allowed_origins="https://olimpo-tarjeta-viva.pages.dev/, https://app.eolimpo.com",
        database_url="postgres://user:pass@db.supabase.co:5432/postgres?sslmode=require",
        storage_backend="supabase",
        supabase_url="https://demo.supabase.co",
        supabase_service_role_key="service-role-test-key",
        supabase_storage_bucket="olimpo-cards",
        static_dir=str(tmp_path / "static"),
    )

    assert prod_settings.cors_origin_list == [
        "https://olimpo-tarjeta-viva.pages.dev",
        "https://app.eolimpo.com",
    ]
    assert prod_settings.normalized_database_url.startswith("postgresql+psycopg://")
    assert prod_settings.database_dialect == "postgresql"

    class FakeResp:
        status_code = 200
        text = '{"Key": "olimpo-cards/cards/abc.jpg"}'

    captured = {}

    def fake_post(url, content, headers, timeout):
        captured["url"] = url
        captured["content_type"] = headers["Content-Type"]
        return FakeResp()

    monkeypatch.setattr("app.services.storage.httpx.post", fake_post)
    storage = MediaStorageService(prod_settings)
    public_url = storage.save_card("abc", b"fake-jpeg-bytes")
    assert captured["url"] == "https://demo.supabase.co/storage/v1/object/olimpo-cards/cards/abc.jpg"
    assert captured["content_type"] == "image/jpeg"
    assert public_url == "https://demo.supabase.co/storage/v1/object/public/olimpo-cards/cards/abc.jpg"
