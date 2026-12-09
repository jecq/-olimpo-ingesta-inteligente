from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


HotspotType = Literal[
    "phone",
    "whatsapp",
    "email",
    "web",
    "social",
    "qr",
    "location",
    "product",
]


# =============================================================================
# 1. Modelos de Structured Outputs para Google Gemini (JSON Schema estricto)
# =============================================================================


class SocialMediaLinks(BaseModel):
    facebook: Optional[str] = Field(default=None, description="URL o usuario de Facebook si aparece en la tarjeta")
    instagram: Optional[str] = Field(default=None, description="URL o usuario de Instagram si aparece en la tarjeta")
    tiktok: Optional[str] = Field(default=None, description="URL o usuario de TikTok si aparece en la tarjeta")


class MerchantProfile(BaseModel):
    commercial_name: str = Field(description="Nombre comercial o marca principal del negocio")
    legal_name: Optional[str] = Field(default=None, description="Razón social si aparece en la tarjeta (ej. S.A.C., E.I.R.L.)")
    ruc: Optional[str] = Field(default=None, description="Número de RUC (11 dígitos en Perú) si figura")
    tagline: Optional[str] = Field(default=None, description="Eslogan o breve descripción del negocio")
    phone: Optional[str] = Field(default=None, description="Teléfono fijo o celular principal")
    whatsapp: Optional[str] = Field(default=None, description="Número de WhatsApp (puede coincidir con el celular)")
    email: Optional[str] = Field(default=None, description="Correo electrónico de contacto")
    address: Optional[str] = Field(default=None, description="Dirección física, distrito o referencia")
    website: Optional[str] = Field(default=None, description="Sitio web o dominio si aparece")
    has_ecommerce_signal: bool = Field(
        default=False,
        description="True solo si la tarjeta menciona explícitamente tienda virtual, carrito web o e-commerce",
    )
    social_media: SocialMediaLinks = Field(default_factory=SocialMediaLinks)


class ClassificationResult(BaseModel):
    sector: str = Field(description="Macro-sector económico del negocio")
    category: str = Field(description="Categoría comercial principal")
    subcategory: str = Field(description="Subcategoría o especialidad específica")
    target_saas: str = Field(
        description="Vertical SaaS eOlimpo asignada según taxonomy.json (OptiAbarrotes, OptiClean, OptiSalud, OptiLuxury, OptiModa, OptiTech, OptiGastro u OptiCore)"
    )
    confidence_score: float = Field(ge=0.0, le=1.0, description="Nivel de confianza entre 0.0 y 1.0")
    reasoning: Optional[str] = Field(default=None, description="Breve justificación del enrutamiento")


class GeminiHotspot(BaseModel):
    label: str = Field(description="Etiqueta breve legible para el usuario (ej. WhatsApp Pedidos, Instagram, Dirección)")
    type: HotspotType = Field(description="Tipo de zona clicable")
    bbox: List[int] = Field(
        min_length=4,
        max_length=4,
        description="Coordenadas normalizadas [ymin, xmin, ymax, xmax] en escala 0 a 1000 sobre la tarjeta rectificada",
    )
    raw_value: Optional[str] = Field(default=None, description="Texto, número, URL o nombre del elemento detectado")
    action_url: Optional[str] = Field(
        default=None,
        description="URL de acción generada (tel:, https://wa.me/, mailto:, https://..., etc.)",
    )
    product_index: Optional[int] = Field(
        default=None,
        description="Índice 0-based dentro de products_detected cuando type == 'product'",
    )


class GeminiProductDetected(BaseModel):
    name: str = Field(description="Nombre del producto o servicio visible en la tarjeta")
    description: Optional[str] = Field(default=None, description="Descripción corta del producto o servicio")
    price_pen: Optional[float] = Field(
        default=None,
        description="Precio en Soles (PEN) si es visible o sugerido; null si no figura",
    )
    category_tag: Optional[str] = Field(default=None, description="Etiqueta de categoría del producto")
    bbox: List[int] = Field(
        min_length=4,
        max_length=4,
        description="Coordenadas normalizadas [ymin, xmin, ymax, xmax] en escala 0 a 1000 del producto visible",
    )


class GeminiDigitalSignals(BaseModel):
    missing_assets_notes: Optional[str] = Field(
        default=None,
        description="Observación breve de brechas digitales visibles en la tarjeta",
    )


class GeminiExtractionPayload(BaseModel):
    """Esquema raíz de salida estructurada en una sola llamada a Gemini."""

    clockwise_rotation_needed: int = Field(
        default=0,
        ge=0,
        le=270,
        description=(
            "Grados en sentido horario (solo 0, 90, 180 o 270) que debe rotarse la imagen "
            "para que el texto principal de la tarjeta se lea derecho de izquierda a derecha. "
            "Usa 0 si ya está derecha, 180 si está de cabeza, 90 si el texto sube verticalmente "
            "y 270 si el texto baja verticalmente."
        ),
    )
    merchant_profile: MerchantProfile
    classification: ClassificationResult
    interactive_hotspots: List[GeminiHotspot] = Field(default_factory=list)
    products_detected: List[GeminiProductDetected] = Field(default_factory=list)
    digital_signals: Optional[GeminiDigitalSignals] = None


# =============================================================================
# 2. Modelos enriquecidos de API (concrops, URLs normalizadas y auditoría PEN)
# =============================================================================


class InteractiveHotspot(BaseModel):
    id: str
    label: str
    type: HotspotType
    bbox: List[int] = Field(min_length=4, max_length=4)
    raw_value: Optional[str] = None
    action_url: str
    product_id: Optional[str] = None


class ProductDetected(BaseModel):
    id: str
    sku_code: str
    name: str
    description: Optional[str] = None
    price_pen: float
    price_estimated: bool = False
    category_tag: Optional[str] = None
    bbox: List[int] = Field(min_length=4, max_length=4)
    crop_url: Optional[str] = None


class ModularServiceItem(BaseModel):
    asset_key: str
    code: str
    name: str
    short_label: str
    description: str
    setup_pen: float
    monthly_maintenance_pen: float
    priority: int


class IntegralPackageQuote(BaseModel):
    code: str
    name: str
    description: str
    included_assets: List[str]
    setup_pen: float
    monthly_maintenance_pen: float
    setup_savings_pen: float
    monthly_savings_pen: float


class DigitalGapsAudit(BaseModel):
    currency: str = "PEN"
    currency_symbol: str = "S/"
    tax_note: str
    digital_maturity_score: int = Field(ge=0, le=100)
    present_assets: List[str] = Field(default_factory=list)
    missing_assets: List[str] = Field(default_factory=list)
    modular_items: List[ModularServiceItem] = Field(default_factory=list)
    partial_quote_total_setup_pen: float
    partial_quote_monthly_pen: float
    integral_package: IntegralPackageQuote
    recommended_option: Literal["integral", "modular", "none"]
    whatsapp_pitch_text: str


class CaptureMetadata(BaseModel):
    seller_id: Optional[str] = None
    zone: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None


class VisionProcessingInfo(BaseModel):
    perspective_corrected: bool
    exif_orientation_applied: bool = False
    rotation_applied_degrees: int = 0
    original_width: int
    original_height: int
    rectified_width: int
    rectified_height: int
    enhancements_applied: List[str] = Field(default_factory=list)


class CardIngestionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    ingestion_id: str
    tenant_id: str
    status: str = "completed"
    extraction_engine: str
    created_at: datetime
    card_image_url: str
    capture_metadata: CaptureMetadata
    vision_info: VisionProcessingInfo
    merchant_profile: MerchantProfile
    classification: ClassificationResult
    interactive_hotspots: List[InteractiveHotspot]
    products_detected: List[ProductDetected]
    digital_gaps_audit: DigitalGapsAudit


class CardSummaryItem(BaseModel):
    ingestion_id: str
    commercial_name: str
    target_saas: str
    sector: str
    zone: Optional[str] = None
    seller_id: Optional[str] = None
    card_image_url: str
    products_count: int
    missing_assets_count: int
    created_at: datetime


# =============================================================================
# 3. Contrato simulado de provisión para SaaS Opti[NN]
# =============================================================================


class ProvisionPreviewRequest(BaseModel):
    ingestion_id: str = Field(description="ID de la ingesta previamente guardada")
    selected_quote_mode: Literal["integral", "modular"] = Field(
        default="integral",
        description="Modalidad comercial seleccionada por el vendedor",
    )
    selected_asset_keys: Optional[List[str]] = Field(
        default=None,
        description="Lista opcional de claves de activos si selected_quote_mode == 'modular'",
    )


class ProvisionPreviewResponse(BaseModel):
    contract_version: str = "2025.1"
    event: str = "eolimpo.ingestion.card_ready_for_provision"
    event_id: str
    idempotency_key: str
    generated_at: datetime
    simulation_mode: bool = True
    target_saas: str
    webhook_target_pattern: str
    headers_preview: Dict[str, str]
    payload: Dict[str, Any]
