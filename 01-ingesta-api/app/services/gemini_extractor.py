from __future__ import annotations

import logging
import re
from typing import List, Optional, Tuple
from urllib.parse import quote_plus

from google import genai
from google.genai import types

from app.config import Settings
from app.schemas import (
    ClassificationResult,
    GeminiDigitalSignals,
    GeminiExtractionPayload,
    GeminiHotspot,
    GeminiProductDetected,
    HotspotType,
    InteractiveHotspot,
    MerchantProfile,
    ProductDetected,
    SocialMediaLinks,
)
from app.services.taxonomy import TaxonomyService

logger = logging.getLogger(__name__)


def _digits_only(value: str) -> str:
    return re.sub(r"\D+", "", value or "")


def _format_pe_phone_e164(raw: str) -> str:
    digits = _digits_only(raw)
    if not digits:
        return ""
    if digits.startswith("51") and len(digits) >= 11:
        return f"+{digits}"
    if len(digits) == 9 and digits.startswith("9"):
        return f"+51{digits}"
    if len(digits) in (7, 8):
        return f"+51{digits}"
    return f"+{digits}"


def normalize_action_url(
    hotspot_type: HotspotType,
    raw_value: Optional[str],
    proposed_url: Optional[str],
    merchant: MerchantProfile,
    product_id: Optional[str] = None,
) -> str:
    """Genera o normaliza un action_url seguro y accionable según el tipo de hotspot."""
    val = (raw_value or "").strip()
    prop = (proposed_url or "").strip()

    if hotspot_type == "product":
        return f"#product-{product_id}" if product_id else "#products"

    if hotspot_type == "phone":
        e164 = _format_pe_phone_e164(val or merchant.phone or merchant.whatsapp or "")
        return f"tel:{e164}" if e164 else "tel:"

    if hotspot_type == "whatsapp":
        e164 = _format_pe_phone_e164(val or merchant.whatsapp or merchant.phone or "")
        wa_digits = e164.lstrip("+")
        if wa_digits:
            msg = quote_plus(f"Hola {merchant.commercial_name}, vi su Tarjeta Viva en eOlimpo y quisiera información.")
            return f"https://wa.me/{wa_digits}?text={msg}"
        return prop if prop.startswith("https://wa.me/") else "https://wa.me/"

    if hotspot_type == "email":
        email = val if "@" in val else (merchant.email or "")
        return f"mailto:{email}" if email else "mailto:"

    if hotspot_type == "location":
        query = val or merchant.address or merchant.commercial_name
        return f"https://www.google.com/maps/search/?api=1&query={quote_plus(query)}"

    if hotspot_type == "social":
        if prop.startswith(("http://", "https://")):
            return prop
        lower = val.lower()
        handle = val.lstrip("@").strip()
        if "tiktok" in lower:
            return f"https://www.tiktok.com/@{handle.split('/')[-1].lstrip('@')}"
        if "facebook" in lower or "fb.com" in lower:
            slug = handle.split("/")[-1]
            return f"https://www.facebook.com/{slug}"
        if "instagram" in lower or handle.startswith("@") or (merchant.social_media.instagram and handle):
            slug = handle.split("/")[-1].lstrip("@")
            return f"https://www.instagram.com/{slug}"
        if merchant.social_media.instagram:
            return normalize_action_url("social", merchant.social_media.instagram, None, merchant)
        if merchant.social_media.facebook:
            return normalize_action_url("social", merchant.social_media.facebook, None, merchant)
        return f"https://www.instagram.com/{handle}" if handle else "https://instagram.com"

    if hotspot_type in ("web", "qr"):
        candidate = prop or val or merchant.website or ""
        if candidate.startswith(("http://", "https://", "tel:", "mailto:")):
            return candidate
        if candidate and "." in candidate and " " not in candidate:
            return f"https://{candidate}"
        if merchant.website:
            w = merchant.website.strip()
            return w if w.startswith(("http://", "https://")) else f"https://{w}"
        return f"https://www.google.com/search?q={quote_plus(merchant.commercial_name)}"

    return prop or "#"


def clamp_bbox(bbox: List[int]) -> List[int]:
    if len(bbox) != 4:
        return [100, 100, 250, 400]
    ymin, xmin, ymax, xmax = [max(0, min(1000, int(round(v)))) for v in bbox]
    if ymax <= ymin:
        ymax = min(1000, ymin + 40)
    if xmax <= xmin:
        xmax = min(1000, xmin + 80)
    return [ymin, xmin, ymax, xmax]


class GeminiCardExtractor:
    """Extrae datos, clasificación, hotspots y productos en una sola llamada con google-genai."""

    def __init__(self, settings: Settings, taxonomy: TaxonomyService) -> None:
        self.settings = settings
        self.taxonomy = taxonomy

    def _build_prompt(self) -> str:
        taxonomy_context = self.taxonomy.build_prompt_context()
        return (
            "Eres un especialista senior en visión por computador y transformación digital para PyMEs de Latinoamérica "
            "(ecosistema eOlimpo Enterprise, Perú).\n"
            "Analiza la imagen rectificada de esta tarjeta de negocio / volante comercial y devuelve EXCLUSIVAMENTE "
            "un JSON que cumpla exactamente el esquema proporcionado.\n\n"
            "REGLAS ESTRICTAS:\n"
            "0. `clockwise_rotation_needed`: Evalúa la orientación de lectura del texto principal de la tarjeta en la imagen "
            "recibida. Devuelve `0` si el texto ya está derecho y legible horizontalmente, `180` si está de cabeza, "
            "`90` si necesita girar 90° en sentido horario para leerse derecho, o `270` si necesita girar 270° en sentido horario. "
            "Las coordenadas `bbox` deben expresarse respecto a la imagen TAL COMO LA RECIBES (el backend rotará imagen y bboxes juntos).\n"
            "1. `merchant_profile`: Extrae fielmente lo visible (nombre comercial, razón social, RUC si figura, "
            "teléfono, WhatsApp, email, dirección, sitio web y redes sociales Facebook/Instagram/TikTok). No inventes "
            "cuentas de redes sociales ni sitios web que NO aparezcan en la tarjeta.\n"
            "2. `classification`: Clasifica el negocio y elige el `target_saas` exacto de esta taxonomía oficial:\n"
            f"{taxonomy_context}\n"
            "3. `interactive_hotspots`: Detecta CADA zona interactiva visible en la imagen (teléfono, WhatsApp, correo, "
            "web, ícono o usuario de red social, código QR, dirección/ubicación y productos/servicios destacados). "
            "Usa coordenadas normalizadas `[ymin, xmin, ymax, xmax]` en escala entera 0..1000 relativas a la imagen.\n"
            "   - Genera `action_url` en formato válido (`tel:+51...`, `https://wa.me/51...`, `mailto:...`, `https://...`).\n"
            "   - Si el hotspot corresponde a un producto/servicio en `products_detected`, usa `type='product'` y enlaza `product_index`.\n"
            "4. `products_detected`: Si la tarjeta muestra fotos, ilustraciones o bloques visuales de productos o servicios, "
            "devuélvelos con su `bbox` preciso `[ymin, xmin, ymax, xmax]` (0..1000) para recortarlos como SKU de mini-tienda. "
            "Si muestra un precio en Soles (S/), inclúyelo en `price_pen`; si no muestra precio, deja `price_pen` en null.\n"
            "5. Responde en español."
        )

    def extract(self, image_jpeg_bytes: bytes) -> Tuple[GeminiExtractionPayload, str]:
        """Ejecuta extracción real con Gemini API o fallback demo controlado si está habilitado."""
        api_key = (self.settings.gemini_api_key or "").strip()
        is_placeholder_key = (
            not api_key
            or api_key.lower() in {"demo", "mock", "your_gemini_api_key_here", "changeme"}
        )

        if is_placeholder_key:
            if self.settings.allow_demo_fallback:
                logger.warning(
                    "GEMINI_API_KEY no configurada (modo demo activo). Devolviendo extracción estructurada simulada."
                )
                return self._build_demo_payload(), f"{self.settings.gemini_model} (demo-fallback)"
            raise RuntimeError(
                "GEMINI_API_KEY no está configurada y ALLOW_DEMO_FALLBACK=false. "
                "Define GEMINI_API_KEY en tu archivo .env para ejecutar la extracción con Gemini."
            )

        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=self.settings.gemini_model,
            contents=[
                types.Part.from_bytes(data=image_jpeg_bytes, mime_type="image/jpeg"),
                self._build_prompt(),
            ],
            config=types.GenerateContentConfig(
                temperature=0.1,
                response_mime_type="application/json",
                response_schema=GeminiExtractionPayload,
            ),
        )

        if getattr(response, "parsed", None) is not None:
            parsed = response.parsed
            if isinstance(parsed, GeminiExtractionPayload):
                return parsed, self.settings.gemini_model
            return GeminiExtractionPayload.model_validate(parsed), self.settings.gemini_model

        raw_text = (response.text or "").strip()
        if not raw_text:
            raise RuntimeError("Gemini devolvió una respuesta vacía al analizar la tarjeta.")

        return GeminiExtractionPayload.model_validate_json(raw_text), self.settings.gemini_model

    @staticmethod
    def _build_demo_payload() -> GeminiExtractionPayload:
        """Payload determinístico realista para pruebas locales sin API key."""
        return GeminiExtractionPayload(
            merchant_profile=MerchantProfile(
                commercial_name="Bodega & Licorería Don Pepe",
                legal_name="INVERSIONES DON PEPE E.I.R.L.",
                ruc="20608451239",
                tagline="Abarrotes, bebidas heladas y delivery rápido en 20 min",
                phone="+51 987 654 321",
                whatsapp="+51 987 654 321",
                email="pedidos@bodegadonpepe.pe",
                address="Av. Los Próceres 482, Santiago de Surco, Lima",
                website=None,
                has_ecommerce_signal=False,
                social_media=SocialMediaLinks(
                    facebook="fb.com/BodegaDonPepeSurco",
                    instagram=None,
                    tiktok=None,
                ),
            ),
            classification=ClassificationResult(
                sector="Comercio Minorista y Consumo Masivo",
                category="Bodega",
                subcategory="Bodega y Minimarket con Delivery",
                target_saas="OptiAbarrotes",
                confidence_score=0.94,
                reasoning="Comercio minorista de abarrotes, bebidas y consumo diario con atención por WhatsApp.",
            ),
            products_detected=[
                GeminiProductDetected(
                    name="Pack Canasta Familiar Básica",
                    description="Arroz 5kg, aceite vegetal 1L, azúcar rubia 2kg y menestras seleccionadas.",
                    price_pen=54.90,
                    category_tag="Abarrotes",
                    bbox=[490, 540, 810, 745],
                ),
                GeminiProductDetected(
                    name="Six-Pack Bebidas Heladas",
                    description="Combo refrescante listo para delivery inmediato a domicilio.",
                    price_pen=28.50,
                    category_tag="Bebidas",
                    bbox=[490, 760, 810, 955],
                ),
            ],
            interactive_hotspots=[
                GeminiHotspot(
                    label="Llamar a Bodega Don Pepe",
                    type="phone",
                    bbox=[430, 55, 515, 450],
                    raw_value="+51 987 654 321",
                    action_url="tel:+51987654321",
                ),
                GeminiHotspot(
                    label="Pedir por WhatsApp",
                    type="whatsapp",
                    bbox=[530, 55, 620, 460],
                    raw_value="+51 987 654 321",
                    action_url="https://wa.me/51987654321",
                ),
                GeminiHotspot(
                    label="Enviar Correo",
                    type="email",
                    bbox=[635, 55, 710, 470],
                    raw_value="pedidos@bodegadonpepe.pe",
                    action_url="mailto:pedidos@bodegadonpepe.pe",
                ),
                GeminiHotspot(
                    label="Facebook Oficial",
                    type="social",
                    bbox=[725, 55, 805, 430],
                    raw_value="fb.com/BodegaDonPepeSurco",
                    action_url="https://www.facebook.com/BodegaDonPepeSurco",
                ),
                GeminiHotspot(
                    label="Cómo llegar (Google Maps)",
                    type="location",
                    bbox=[825, 55, 930, 520],
                    raw_value="Av. Los Próceres 482, Santiago de Surco, Lima",
                ),
                GeminiHotspot(
                    label="Pack Canasta Familiar Básica",
                    type="product",
                    bbox=[490, 540, 810, 745],
                    raw_value="Pack Canasta Familiar Básica - S/ 54.90",
                    product_index=0,
                ),
                GeminiHotspot(
                    label="Six-Pack Bebidas Heladas",
                    type="product",
                    bbox=[490, 760, 810, 955],
                    raw_value="Six-Pack Bebidas Heladas - S/ 28.50",
                    product_index=1,
                ),
            ],
            digital_signals=GeminiDigitalSignals(
                missing_assets_notes="Cuenta con Facebook, pero carece de sitio web propio, tienda virtual, Instagram y TikTok."
            ),
        )


def enrich_hotspots_and_products(
    payload: GeminiExtractionPayload,
    ingestion_id: str,
    product_crop_urls: List[Optional[str]],
) -> Tuple[List[ProductDetected], List[InteractiveHotspot]]:
    """Convierte las salidas de Gemini en entidades enriquecidas con SKU, crop_url y action_url válidos."""
    short_id = ingestion_id.split("-")[0].upper()
    products: List[ProductDetected] = []

    for idx, prod in enumerate(payload.products_detected):
        prod_id = f"prod-{idx + 1}"
        price_estimated = prod.price_pen is None or prod.price_pen <= 0
        price_val = round(float(prod.price_pen), 2) if not price_estimated else 29.90
        crop_url = product_crop_urls[idx] if idx < len(product_crop_urls) else None

        products.append(
            ProductDetected(
                id=prod_id,
                sku_code=f"SKU-{short_id}-{idx + 1:02d}",
                name=prod.name.strip() or f"Producto #{idx + 1}",
                description=prod.description,
                price_pen=price_val,
                price_estimated=price_estimated,
                category_tag=prod.category_tag,
                bbox=clamp_bbox(prod.bbox),
                crop_url=crop_url,
            )
        )

    hotspots: List[InteractiveHotspot] = []
    linked_product_ids = set()

    for idx, hs in enumerate(payload.interactive_hotspots):
        linked_prod_id: Optional[str] = None
        if hs.type == "product" and products:
            p_idx = hs.product_index if hs.product_index is not None else 0
            if 0 <= p_idx < len(products):
                linked_prod_id = products[p_idx].id
                linked_product_ids.add(linked_prod_id)

        action_url = normalize_action_url(
            hotspot_type=hs.type,
            raw_value=hs.raw_value,
            proposed_url=hs.action_url,
            merchant=payload.merchant_profile,
            product_id=linked_prod_id,
        )
        hotspots.append(
            InteractiveHotspot(
                id=f"hs-{idx + 1}",
                label=hs.label.strip() or hs.type.capitalize(),
                type=hs.type,
                bbox=clamp_bbox(hs.bbox),
                raw_value=hs.raw_value,
                action_url=action_url,
                product_id=linked_prod_id,
            )
        )

    # Garantizar que todo producto recortado tenga su hotspot interactivo sobre la tarjeta
    for prod in products:
        if prod.id not in linked_product_ids:
            hotspots.append(
                InteractiveHotspot(
                    id=f"hs-{len(hotspots) + 1}",
                    label=prod.name,
                    type="product",
                    bbox=prod.bbox,
                    raw_value=f"{prod.name} - S/ {prod.price_pen:.2f}",
                    action_url=f"#product-{prod.id}",
                    product_id=prod.id,
                )
            )

    return products, hotspots
