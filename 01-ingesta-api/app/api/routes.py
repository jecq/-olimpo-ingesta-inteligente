from __future__ import annotations

import logging
import time
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db.database import get_db
from app.db.models import CardIngestion
from app.schemas import (
    CaptureMetadata,
    CardIngestionResponse,
    CardSummaryItem,
    ClassificationResult,
    DigitalGapsAudit,
    InteractiveHotspot,
    MerchantProfile,
    ProductDetected,
    ProvisionPreviewRequest,
    ProvisionPreviewResponse,
    VisionProcessingInfo,
)
from app.services.audit import DigitalAuditService
from app.services.gemini_extractor import GeminiCardExtractor, enrich_hotspots_and_products
from app.services.provision import build_provision_preview
from app.services.storage import MediaStorageService
from app.services.taxonomy import TaxonomyService
from app.services.vision import (
    extract_normalized_crop_png,
    finalize_card_image,
    preprocess_card,
    rotate_bbox_clockwise,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["Olimpo Ingesta Inteligente"])

ALLOWED_IMAGE_CONTENT_TYPES = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp",
    "image/bmp",
    "image/tiff",
}
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}


def get_taxonomy_service(settings: Settings = Depends(get_settings)) -> TaxonomyService:
    return TaxonomyService(settings.taxonomy_path)


def get_audit_service(settings: Settings = Depends(get_settings)) -> DigitalAuditService:
    return DigitalAuditService(settings.tarifario_path)


def get_card_extractor(
    settings: Settings = Depends(get_settings),
    taxonomy: TaxonomyService = Depends(get_taxonomy_service),
) -> GeminiCardExtractor:
    return GeminiCardExtractor(settings=settings, taxonomy=taxonomy)


def get_storage_service(settings: Settings = Depends(get_settings)) -> MediaStorageService:
    return MediaStorageService(settings=settings)


def _record_to_response(record: CardIngestion) -> CardIngestionResponse:
    return CardIngestionResponse(
        ingestion_id=record.ingestion_id,
        tenant_id=record.tenant_id,
        status=record.status,
        extraction_engine=record.extraction_engine,
        created_at=record.created_at,
        card_image_url=record.card_image_url,
        capture_metadata=CaptureMetadata(
            seller_id=record.seller_id,
            zone=record.zone,
            lat=record.lat,
            lng=record.lng,
        ),
        vision_info=VisionProcessingInfo.model_validate(record.vision_info),
        merchant_profile=MerchantProfile.model_validate(record.merchant_profile),
        classification=ClassificationResult.model_validate(record.classification),
        interactive_hotspots=[
            InteractiveHotspot.model_validate(item) for item in (record.interactive_hotspots or [])
        ],
        products_detected=[
            ProductDetected.model_validate(item) for item in (record.products_detected or [])
        ],
        digital_gaps_audit=DigitalGapsAudit.model_validate(record.digital_gaps_audit),
    )


def _validate_image_upload(file: UploadFile, content: bytes, max_bytes: int) -> None:
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El archivo de imagen está vacío.",
        )

    if len(content) > max_bytes:
        max_mb = max_bytes // (1024 * 1024)
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"La imagen excede el tamaño máximo permitido de {max_mb} MB.",
        )

    content_type = (file.content_type or "").lower().split(";")[0].strip()
    filename = (file.filename or "").lower()
    has_valid_ext = any(filename.endswith(ext) for ext in ALLOWED_IMAGE_EXTENSIONS)
    has_valid_mime = content_type in ALLOWED_IMAGE_CONTENT_TYPES

    if not has_valid_mime and not (content_type in {"", "application/octet-stream"} and has_valid_ext):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Formato de archivo no soportado. Envía una imagen JPG, PNG o WebP.",
        )


@router.post(
    "/ingest/card",
    response_model=CardIngestionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ingerir tarjeta de negocio física con OpenCV + Gemini 2.5 Flash",
)
async def ingest_card(
    file: UploadFile = File(..., description="Foto de la tarjeta de negocio (JPG/PNG/WebP)"),
    seller_id: Optional[str] = Form(default=None, description="ID del vendedor de campo"),
    zone: Optional[str] = Form(default=None, description="Zona o distrito de captura"),
    lat: Optional[float] = Form(default=None, description="Latitud GPS opcional"),
    lng: Optional[float] = Form(default=None, description="Longitud GPS opcional"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    taxonomy: TaxonomyService = Depends(get_taxonomy_service),
    audit_service: DigitalAuditService = Depends(get_audit_service),
    extractor: GeminiCardExtractor = Depends(get_card_extractor),
    storage: MediaStorageService = Depends(get_storage_service),
) -> CardIngestionResponse:
    t_start = time.perf_counter()
    raw_bytes = await file.read()
    _validate_image_upload(file=file, content=raw_bytes, max_bytes=settings.max_upload_bytes)

    ingestion_id = str(uuid.uuid4())
    logger.info(
        "[TRACE %s] 1/6 UPLOAD recibido | filename=%s | content_type=%s | size=%.1fKB | seller=%s | zone=%s | gps=(%s,%s)",
        ingestion_id,
        file.filename,
        file.content_type,
        len(raw_bytes) / 1024.0,
        seller_id,
        zone,
        lat,
        lng,
    )

    # 1. Preprocesamiento OpenCV: normalización EXIF + homografía nativa + SuperRes/denoise
    t_cv = time.perf_counter()
    try:
        prepared_card = preprocess_card(
            image_bytes=raw_bytes,
            models_dir=settings.models_path,
            enable_superres=settings.enable_superres,
            superres_min_width=settings.superres_min_width,
            target_min_width=settings.target_min_width,
            superres_model_url=settings.superres_model_url,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Error inesperado en OpenCV durante la ingesta %s", ingestion_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No se pudo procesar la imagen con OpenCV.",
        ) from exc
    logger.info(
        "[TRACE %s] 2/6 OPENCV listo (%.0fms) | orig=%dx%d -> rect=%dx%d | exif=%s | homografia=%s",
        ingestion_id,
        (time.perf_counter() - t_cv) * 1000,
        prepared_card.info.original_width,
        prepared_card.info.original_height,
        prepared_card.info.rectified_width,
        prepared_card.info.rectified_height,
        prepared_card.info.exif_orientation_applied,
        prepared_card.info.perspective_corrected,
    )

    # 2. Extracción estructurada en una sola llamada a Google Gemini (google-genai)
    t_ai = time.perf_counter()
    try:
        raw_payload, extraction_engine = extractor.extract(prepared_card.jpeg_bytes)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Error llamando a Gemini API para ingesta %s", ingestion_id)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Error al analizar la tarjeta con Gemini API: {exc}",
        ) from exc

    # 2b. Si Gemini detectó rotación de lectura (90/180/270°), rotar imagen y bboxes ANTES de guardar/recortar
    rotation_deg = int(getattr(raw_payload, "clockwise_rotation_needed", 0) or 0) % 360
    if rotation_deg in (90, 180, 270):
        for hs in raw_payload.interactive_hotspots:
            hs.bbox = rotate_bbox_clockwise(hs.bbox, rotation_deg)
        for prod in raw_payload.products_detected:
            prod.bbox = rotate_bbox_clockwise(prod.bbox, rotation_deg)

    _, final_crop_source_bgr, final_jpeg_bytes, final_vision_info = finalize_card_image(
        prepared=prepared_card,
        clockwise_rotation_degrees=rotation_deg,
    )

    try:
        card_public_url = storage.save_card(ingestion_id=ingestion_id, jpeg_bytes=final_jpeg_bytes)
    except Exception as exc:
        logger.exception("Error guardando tarjeta %s en storage (%s)", ingestion_id, storage.backend)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"No se pudo almacenar la tarjeta procesada: {exc}",
        ) from exc

    logger.info(
        "[TRACE %s] 3/6 EXTRACCION IA lista (%.0fms) | engine=%s | rotacion=%d° | comercio=%s | hotspots_raw=%d | productos_raw=%d | storage=%s | card_url=%s",
        ingestion_id,
        (time.perf_counter() - t_ai) * 1000,
        extraction_engine,
        rotation_deg,
        raw_payload.merchant_profile.commercial_name,
        len(raw_payload.interactive_hotspots),
        len(raw_payload.products_detected),
        storage.backend,
        card_public_url,
    )

    # 3. Validación y enrutamiento determinístico contra taxonomy.json
    resolved_classification = taxonomy.resolve_classification(
        raw=raw_payload.classification,
        merchant=raw_payload.merchant_profile,
    )
    logger.info(
        "[TRACE %s] 4/6 TAXONOMIA resuelta | target_saas=%s | sector=%s | categoria=%s | confianza=%.2f",
        ingestion_id,
        resolved_classification.target_saas,
        resolved_classification.sector,
        resolved_classification.category,
        resolved_classification.confidence_score,
    )

    # 4. Recorte automático de productos/servicios sin halos (desde imagen suavizada) en PNG sin pérdida
    product_crop_urls: List[Optional[str]] = []
    for idx, prod in enumerate(raw_payload.products_detected):
        crop_filename = f"{ingestion_id}_sku_{idx + 1:02d}.png"
        png_bytes = extract_normalized_crop_png(
            image_bgr=final_crop_source_bgr,
            bbox=prod.bbox,
        )
        if png_bytes is None:
            product_crop_urls.append(None)
            continue
        try:
            crop_url = storage.save_crop(filename=crop_filename, png_bytes=png_bytes)
            product_crop_urls.append(crop_url)
        except Exception as exc:
            logger.warning("No se pudo guardar recorte %s: %s", crop_filename, exc)
            product_crop_urls.append(None)

    products_enriched, hotspots_enriched = enrich_hotspots_and_products(
        payload=raw_payload,
        ingestion_id=ingestion_id,
        product_crop_urls=product_crop_urls,
    )

    # 5. Auditoría de brechas digitales y cotización modular/integral en PEN desde tarifario.json
    digital_audit = audit_service.evaluate(
        merchant=raw_payload.merchant_profile,
        classification=resolved_classification,
    )
    logger.info(
        "[TRACE %s] 5/6 SKUs & AUDITORIA | crops=%d | hotspots=%d | brechas=%s | madurez=%d/100 | rec=%s",
        ingestion_id,
        sum(1 for u in product_crop_urls if u),
        len(hotspots_enriched),
        digital_audit.missing_assets,
        digital_audit.digital_maturity_score,
        digital_audit.recommended_option,
    )

    # 6. Persistencia en PostgreSQL/Supabase (o SQLite en pruebas)
    now = datetime.now(timezone.utc)
    record = CardIngestion(
        ingestion_id=ingestion_id,
        tenant_id="eolimpo-pe-default",
        status="completed",
        extraction_engine=extraction_engine,
        seller_id=seller_id.strip() if seller_id else None,
        zone=zone.strip() if zone else None,
        lat=lat,
        lng=lng,
        commercial_name=raw_payload.merchant_profile.commercial_name,
        target_saas=resolved_classification.target_saas,
        sector=resolved_classification.sector,
        card_image_url=card_public_url,
        vision_info=final_vision_info.model_dump(),
        merchant_profile=raw_payload.merchant_profile.model_dump(),
        classification=resolved_classification.model_dump(),
        interactive_hotspots=[h.model_dump() for h in hotspots_enriched],
        products_detected=[p.model_dump() for p in products_enriched],
        digital_gaps_audit=digital_audit.model_dump(),
        created_at=now,
        updated_at=now,
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    logger.info(
        "[TRACE %s] 6/6 PERSISTIDO en SQLite (total %.0fms) | card_url=%s",
        ingestion_id,
        (time.perf_counter() - t_start) * 1000,
        record.card_image_url,
    )

    return _record_to_response(record)


@router.get(
    "/cards",
    response_model=List[CardSummaryItem],
    summary="Listar las tarjetas ingeridas más recientes",
)
def list_cards(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> List[CardSummaryItem]:
    stmt = select(CardIngestion).order_by(desc(CardIngestion.created_at)).limit(limit)
    rows = db.execute(stmt).scalars().all()

    return [
        CardSummaryItem(
            ingestion_id=row.ingestion_id,
            commercial_name=row.commercial_name,
            target_saas=row.target_saas,
            sector=row.sector,
            zone=row.zone,
            seller_id=row.seller_id,
            card_image_url=row.card_image_url,
            products_count=len(row.products_detected or []),
            missing_assets_count=len((row.digital_gaps_audit or {}).get("missing_assets", [])),
            created_at=row.created_at,
        )
        for row in rows
    ]


@router.get(
    "/cards/{ingestion_id}",
    response_model=CardIngestionResponse,
    summary="Obtener detalle completo de una Tarjeta Viva por ingestion_id",
)
def get_card(
    ingestion_id: str,
    db: Session = Depends(get_db),
) -> CardIngestionResponse:
    record = db.get(CardIngestion, ingestion_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No se encontró ninguna tarjeta con ingestion_id '{ingestion_id}'.",
        )
    return _record_to_response(record)


@router.post(
    "/provision/preview",
    response_model=ProvisionPreviewResponse,
    summary="Previsualizar contrato JSON webhook desacoplado para el SaaS Opti[NN]",
)
def provision_preview(
    request: ProvisionPreviewRequest,
    db: Session = Depends(get_db),
) -> ProvisionPreviewResponse:
    record = db.get(CardIngestion, request.ingestion_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No se encontró la ingesta '{request.ingestion_id}' para generar la provisión.",
        )

    card_response = _record_to_response(record)
    return build_provision_preview(
        card=card_response,
        selected_quote_mode=request.selected_quote_mode,
        selected_asset_keys=request.selected_asset_keys,
    )


@router.get("/config/taxonomy", summary="Consultar la taxonomía activa (taxonomy.json)")
def get_taxonomy_config(taxonomy: TaxonomyService = Depends(get_taxonomy_service)):
    return taxonomy.data


@router.get("/config/tarifario", summary="Consultar el tarifario activo en PEN (tarifario.json)")
def get_tarifario_config(audit: DigitalAuditService = Depends(get_audit_service)):
    return audit.data
