from __future__ import annotations

from typing import Literal, Protocol

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from v2.config import SettingsV2, get_settings


class ExtractedItem(BaseModel):
    sku: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1)
    kind: Literal["PRODUCT", "SERVICE"] = "PRODUCT"
    price_pen: float | None = Field(default=None, ge=0)
    is_real_product_crop: bool = False
    bbox: list[int] | None = None


class StructuredExtractionOutput(BaseModel):
    is_commerce_or_service: bool = True
    rejection_reason: str | None = None
    domain_category: Literal[
        "COMMERCE_PRODUCTS", "SERVICE_PROVIDER", "HYBRID_COMMERCE_SERVICE"
    ] = "COMMERCE_PRODUCTS"
    target_vertical: str = "OptiCore"
    confidence_score: float = Field(default=0.9, ge=0.0, le=1.0)
    business_name: str = ""
    category: str = "Comercio"
    whatsapp_e164: str | None = None
    ruc: str | None = None
    location_label: str | None = None
    automation_score: int = Field(default=35, ge=0, le=100)
    maturity_level: Literal[
        "NIVEL_0_ANALOGICO_PURO",
        "NIVEL_1_PRESENCIA_INFORMAL",
        "NIVEL_2_COMERCIO_SEMIDIGITAL",
        "NIVEL_3_DIGITAL_AVANZADO",
    ] = "NIVEL_1_PRESENCIA_INFORMAL"
    missing_channels: list[
        Literal[
            "website",
            "ecommerce",
            "facebook",
            "instagram",
            "tiktok",
            "whatsapp_business",
            "catalog",
            "google_maps",
            "digital_payments",
        ]
    ] = Field(default_factory=list)
    recommended_services: list[dict[str, str | float]] = Field(default_factory=list)
    items: list[ExtractedItem] = Field(default_factory=list)


class GeminiExtractorProtocol(Protocol):
    def extract(
        self,
        *,
        image_jpeg_bytes: bytes,
        asset_type: str,
        zone_id: str | None = None,
    ) -> StructuredExtractionOutput: ...


class GeminiV2Extractor:
    """Extractor estructurado v2 estandarizado en `GEMINI_MODEL=gemini-2.5-flash-lite`."""

    def __init__(self, settings: SettingsV2 | None = None) -> None:
        self.settings = settings or get_settings()
        self.model = self.settings.gemini_model

    def extract(
        self,
        *,
        image_jpeg_bytes: bytes,
        asset_type: str,
        zone_id: str | None = None,
    ) -> StructuredExtractionOutput:
        if not self.settings.gemini_api_key.strip():
            raise RuntimeError(
                "GEMINI_API_KEY no configurada y ALLOW_DEMO_FALLBACK=false en producción."
            )

        client = genai.Client(api_key=self.settings.gemini_api_key.strip())
        prompt = (
            "Analiza la imagen y responde estrictamente el JSON del esquema. "
            "Ejecuta triaje (solo comercios y proveedores de servicios son admitidos; "
            "si es un meme, selfie sin comercio o documento ajeno, marca is_commerce_or_service=false "
            "con rejection_reason). Detecta rubro Opti[NN] o PENDING_LABS si es un rubro nuevo. "
            f"asset_type={asset_type}, zone_id={zone_id or ''}."
        )

        response = client.models.generate_content(
            model=self.model,
            contents=[
                types.Part.from_bytes(data=image_jpeg_bytes, mime_type="image/jpeg"),
                prompt,
            ],
            config=types.GenerateContentConfig(
                temperature=0.1,
                response_mime_type="application/json",
                response_schema=StructuredExtractionOutput,
            ),
        )
        return StructuredExtractionOutput.model_validate_json(response.text)
