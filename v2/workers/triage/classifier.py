from __future__ import annotations

from typing import Literal, Protocol

from google import genai
from google.genai import types
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from v2.config import SettingsV2, get_settings
from v2.models.entities import VerticalRegistry

CONFIDENCE_THRESHOLD_IMMEDIATE = 0.80


class AuditEvidenceFlags(BaseModel):
    """Evidencia booleana explícita extraída del insumo (sin inferencias ni alucinaciones)."""

    has_website: bool = False
    has_ecommerce: bool = False
    has_facebook_fanpage: bool = False
    has_instagram: bool = False
    has_tiktok: bool = False
    has_whatsapp: bool = False
    has_whatsapp_business: bool = False
    has_structured_catalog: bool = False
    has_visible_prices: bool = False
    has_physical_address: bool = False
    has_google_maps_pin: bool = False
    accepts_yape_or_plin: bool = False
    has_verified_gateway_or_antifraud: bool = False


class TriageItemCandidate(BaseModel):
    sku: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1)
    kind: Literal["PRODUCT", "SERVICE"] = "PRODUCT"
    price_pen: float | None = Field(default=None, ge=0)
    is_real_product_crop: bool = False
    bbox: list[int] | None = None


class SocialChannelsExtracted(BaseModel):
    """Canales sociales/web explícitos detectados (sin dict abierto por compatibilidad Gemini)."""

    facebook: str | None = None
    instagram: str | None = None
    tiktok: str | None = None
    website: str | None = None
    email: str | None = None

    def to_clean_dict(self) -> dict[str, str] | None:
        cleaned = {
            k: v.strip()
            for k, v in self.model_dump(exclude_none=True).items()
            if isinstance(v, str) and v.strip()
        }
        return cleaned or None


class TriageExtractionResult(BaseModel):
    """Salida estructurada estricta del clasificador de triaje Gemini v2."""

    triage_decision: Literal[
        "ADMITTED", "REJECTED_OUT_OF_SCOPE", "REJECTED_UNREADABLE"
    ] = "ADMITTED"
    rejection_reason: str | None = None
    domain_category: Literal[
        "COMMERCE_PRODUCTS", "SERVICE_PROVIDER", "HYBRID_COMMERCE_SERVICE"
    ] = "COMMERCE_PRODUCTS"
    target_vertical: str = "PENDING_LABS"
    confidence_score: float = Field(default=0.9, ge=0.0, le=1.0)
    business_name: str = ""
    category: str = "Comercio"
    whatsapp_e164: str | None = None
    ruc: str | None = None
    location_label: str | None = None
    social_channels: SocialChannelsExtracted | None = None
    audit_evidence: AuditEvidenceFlags = Field(default_factory=AuditEvidenceFlags)
    items: list[TriageItemCandidate] = Field(default_factory=list)

    def social_channels_dict(self) -> dict[str, str] | None:
        if self.social_channels is None:
            return None
        return self.social_channels.to_clean_dict()


class TriageClassifierProtocol(Protocol):
    def classify_image(
        self,
        *,
        image_jpeg_bytes: bytes,
        asset_type: str,
        zone_id: str | None = None,
    ) -> TriageExtractionResult: ...

    def classify_catalog_text(
        self,
        *,
        catalog_excerpt: str,
        items_count: int,
        zone_id: str | None = None,
    ) -> TriageExtractionResult: ...


class GeminiTriageClassifier:
    """Compuerta de triaje estricto usando `GEMINI_MODEL=gemini-2.5-flash-lite` y `ALLOW_DEMO_FALLBACK=false`."""

    def __init__(self, settings: SettingsV2 | None = None) -> None:
        self.settings = settings or get_settings()
        self.model = self.settings.gemini_model

    def _require_gemini_client(self) -> genai.Client:
        if self.settings.allow_demo_fallback:
            raise RuntimeError("ALLOW_DEMO_FALLBACK debe permanecer en false en v2.")
        key = self.settings.gemini_api_key.strip()
        if not key:
            raise RuntimeError(
                "GEMINI_API_KEY no configurada y ALLOW_DEMO_FALLBACK=false en producción."
            )
        return genai.Client(api_key=key)

    def classify_image(
        self,
        *,
        image_jpeg_bytes: bytes,
        asset_type: str,
        zone_id: str | None = None,
    ) -> TriageExtractionResult:
        client = self._require_gemini_client()
        prompt = (
            "Eres la compuerta clínica de triaje comercial de eOlimpo Enterprise. "
            "SOLO admite comercios de productos o proveedores de servicios reales (`triage_decision='ADMITTED'`). "
            "Si la imagen es una invitación social, parte matrimonial, meme, selfie sin comercio, "
            "documento personal o texto ajeno a ventas, responde `triage_decision='REJECTED_OUT_OF_SCOPE'` "
            "con `rejection_reason` claro. Si es ilegible, responde `REJECTED_UNREADABLE`. "
            "Mapea `target_vertical` únicamente a uno de: OptiAbarrotes, OptiClean, OptiHuevos, "
            "OptiZapatos, OptiGastro, OptiSalud, OptiBelleza, OptiModa, OptiTech, o PENDING_LABS "
            "si es un rubro nuevo. Marca `audit_evidence` estrictamente solo con lo visible en la imagen "
            "sin inventar redes ni webs. Marca `is_real_product_crop=true` solo cuando haya foto o "
            "ilustración real de un producto (nunca sobre texto puro). "
            f"asset_type={asset_type}, zone_id={zone_id or ''}."
        )
        response = client.models.generate_content(
            model=self.model,
            contents=[
                types.Part.from_bytes(data=image_jpeg_bytes, mime_type="image/jpeg"),
                prompt,
            ],
            config=types.GenerateContentConfig(
                temperature=0.05,
                response_mime_type="application/json",
                response_schema=TriageExtractionResult,
            ),
        )
        return TriageExtractionResult.model_validate_json(response.text)

    def classify_catalog_text(
        self,
        *,
        catalog_excerpt: str,
        items_count: int,
        zone_id: str | None = None,
    ) -> TriageExtractionResult:
        client = self._require_gemini_client()
        prompt = (
            "Clasifica este extracto tabular/PDF de catálogo comercial hacia uno de los verticales "
            "(OptiAbarrotes, OptiClean, OptiHuevos, OptiZapatos, OptiGastro, OptiSalud, OptiBelleza, "
            "OptiModa, OptiTech o PENDING_LABS). Si no corresponde a un catálogo de comercio/servicios, "
            "marca `triage_decision='REJECTED_OUT_OF_SCOPE'`. "
            f"items_count={items_count}, zone_id={zone_id or ''}.\n\nExtracto:\n{catalog_excerpt[:3000]}"
        )
        response = client.models.generate_content(
            model=self.model,
            contents=[prompt],
            config=types.GenerateContentConfig(
                temperature=0.05,
                response_mime_type="application/json",
                response_schema=TriageExtractionResult,
            ),
        )
        return TriageExtractionResult.model_validate_json(response.text)


def resolve_vertical_routing(
    db: Session,
    *,
    target_vertical: str,
    confidence_score: float,
    confidence_threshold: float = CONFIDENCE_THRESHOLD_IMMEDIATE,
) -> tuple[str, bool, str, str, str | None]:
    """Determina si el vertical es `IMMEDIATE` (activo y confianza >= 0.80) o `PENDING_LABS`.

    Retorna `(resolved_vertical, vertical_exists, routing_status, routing_mode, webhook_url)`.
    """
    if float(confidence_score) < confidence_threshold:
        labs_row = db.get(VerticalRegistry, "PENDING_LABS")
        return (
            "PENDING_LABS",
            False,
            "DEFERRED_LABS_QUEUE",
            "DEFERRED_LABS_1_2H",
            labs_row.webhook_url if labs_row else None,
        )

    vertical_row = db.scalar(
        select(VerticalRegistry).where(
            VerticalRegistry.vertical_code == target_vertical,
            VerticalRegistry.is_active.is_(True),
        )
    )
    if vertical_row is None or vertical_row.routing_mode == "DEFERRED_LABS":
        labs_row = db.get(VerticalRegistry, "PENDING_LABS")
        return (
            "PENDING_LABS",
            False,
            "DEFERRED_LABS_QUEUE",
            "DEFERRED_LABS_1_2H",
            labs_row.webhook_url if labs_row else None,
        )

    return (
        vertical_row.vertical_code,
        True,
        "IMMEDIATE_PROVISIONED",
        "IMMEDIATE",
        vertical_row.webhook_url,
    )
