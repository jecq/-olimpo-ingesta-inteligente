from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import DateTime, Float, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class CardIngestion(Base):
    """Registro persistido de una tarjeta física ingerida.

    Incluye `tenant_id` y `seller_id` indexados para transición directa a PostgreSQL con RLS.
    """

    __tablename__ = "card_ingestions"

    ingestion_id: Mapped[str] = mapped_column(String(36), primary_key=True, index=True)
    tenant_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True, default="eolimpo-pe-default")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="completed")
    extraction_engine: Mapped[str] = mapped_column(String(64), nullable=False, default="gemini-2.5-flash")

    # Metadatos de captura en campo
    seller_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    zone: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    lat: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    lng: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Campos clave denormalizados para consultas rápidas e índices RLS/analítica
    commercial_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    target_saas: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    sector: Mapped[str] = mapped_column(String(128), nullable=False)
    card_image_url: Mapped[str] = mapped_column(String(512), nullable=False)

    # Payloads estructurados JSON
    vision_info: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    merchant_profile: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    classification: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    interactive_hotspots: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    products_detected: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    digital_gaps_audit: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        index=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
