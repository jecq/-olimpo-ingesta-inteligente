from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from v2.db.session import Base
from v2.models.types import GeoPoint


def utc_now() -> datetime:
    return datetime.now(UTC)


def new_uuid() -> str:
    return str(uuid.uuid4())


class UserAuth(Base):
    """Identidades Google OAuth 2.0 + rol RBAC + teléfono WhatsApp vinculado (E.164)."""

    __tablename__ = "users_auth"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    google_sub: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ACTIVE")
    zone_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    linked_whatsapp: Mapped[str | None] = mapped_column(
        String(24), unique=True, nullable=True, index=True
    )
    merchant_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    created_at_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class VerticalRegistry(Base):
    """Registro configurable de verticales Opti[NN] y cola diferida PENDING_LABS."""

    __tablename__ = "vertical_registry"

    vertical_code: Mapped[str] = mapped_column(String(64), primary_key=True)
    webhook_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    routing_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="IMMEDIATE")


class MerchantMaster(Base):
    """Maestro único de comercios con claves de deduplicación multi-clave y punto PostGIS."""

    __tablename__ = "merchants_master"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    business_name: Mapped[str] = mapped_column(String(255), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    whatsapp_e164: Mapped[str | None] = mapped_column(
        String(24), unique=True, nullable=True, index=True
    )
    ruc: Mapped[str | None] = mapped_column(String(16), nullable=True, index=True)
    zone_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    geo: Mapped[str | None] = mapped_column(GeoPoint(), nullable=True)
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    target_vertical: Mapped[str] = mapped_column(String(64), nullable=False, default="PENDING_LABS")
    automation_score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class IngestionJob(Base):
    """Cola de ingesta asíncrona con idempotencia estricta y almacenamiento crudo en R2 privado."""

    __tablename__ = "ingestion_jobs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users_auth.id"), nullable=False, index=True
    )
    idempotency_key: Mapped[str] = mapped_column(
        String(128), unique=True, nullable=False, index=True
    )
    asset_type: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(48), nullable=False, default="QUEUED", index=True)
    r2_raw_key: Mapped[str] = mapped_column(String(512), nullable=False)
    zone_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    merchant_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("merchants_master.id"), nullable=True, index=True
    )
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    result_payload: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class PaymentVerification(Base):
    """Bitácora inmutable anti-fraude de pagos (Culqi HMAC + Yape/Plin SHA-256 único)."""

    __tablename__ = "payment_verifications"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    idempotency_key: Mapped[str] = mapped_column(
        String(128), unique=True, nullable=False, index=True
    )
    merchant_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    method: Mapped[str] = mapped_column(String(16), nullable=False)
    amount_pen: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="PEN")
    status: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    culqi_event_id: Mapped[str | None] = mapped_column(
        String(128), unique=True, nullable=True, index=True
    )
    operation_hash: Mapped[str | None] = mapped_column(
        String(64), unique=True, nullable=True, index=True
    )
    voucher_object_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    approved_by_user_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("users_auth.id"), nullable=True
    )
    approved_at_utc: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    audit_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
