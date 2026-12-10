from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

AssetTypeLiteral = Literal[
    "BUSINESS_CARD",
    "BROCHURE_FLYER",
    "CATALOG_FILE",
    "FREE_PHOTO",
]

ChannelLiteral = Literal[
    "FIELD_APP",
    "WHATSAPP_VERIFIED",
    "WEB_PORTAL",
    "OPTI_INTERNAL",
]


class PresignIntakeRequest(BaseModel):
    asset_type: AssetTypeLiteral
    mime_type: str = Field(..., min_length=3, max_length=128)
    size_bytes: int = Field(..., gt=0)
    channel: ChannelLiteral = "FIELD_APP"
    sender_whatsapp_e164: str | None = None
    zone_id: str | None = Field(default=None, max_length=64)


class PresignIntakeResponse(BaseModel):
    job_id: str
    upload_url: str
    object_key: str
    expires_in_seconds: int


class CommitIntakeRequest(BaseModel):
    job_id: str | None = Field(default=None, max_length=64)
    object_key: str = Field(..., min_length=5, max_length=512)
    asset_type: AssetTypeLiteral
    zone_id: str | None = Field(default=None, max_length=64)


class CommitIntakeResponse(BaseModel):
    job_id: str
    status: str
    queue: str
    idempotency_key: str


class DiagnosticAuditSummary(BaseModel):
    template_version: str
    automation_score: int
    maturity_level: str
    missing_channels: list[str]
    recommended_services: list[dict[str, Any]]
    partial_pen: float
    integral_pen: float


class ProvisioningEventSummary(BaseModel):
    event_id: str
    target_vertical: str
    routing_mode: str
    delivery_status: str
    http_status_code: int | None = None
    external_tenant_id: str | None = None
    scheduled_for_utc: datetime | None = None
    attempts: int


class JobStatusResponse(BaseModel):
    job_id: str
    user_id: str
    asset_type: str
    status: str
    r2_raw_key: str
    zone_id: str | None = None
    merchant_id: str | None = None
    rejection_reason: str | None = None
    result_payload: dict[str, Any] | None = None
    diagnostic_audit: DiagnosticAuditSummary | None = None
    provisioning_event: ProvisioningEventSummary | None = None
    created_at_utc: datetime
    updated_at_utc: datetime


class WhatsAppPrefilterRequest(BaseModel):
    sender_whatsapp_e164: str = Field(..., min_length=4, max_length=32)


class CulqiWebhookPayload(BaseModel):
    culqi_event_id: str = Field(..., min_length=4, max_length=128)
    event_type: Literal["charge.succeeded", "order.status.changed"] = "charge.succeeded"
    idempotency_key: str = Field(..., min_length=8, max_length=128)
    merchant_id: str = Field(..., min_length=4, max_length=64)
    amount_pen: float = Field(..., gt=0)
    currency: str = Field(default="PEN", min_length=3, max_length=8)


class YapePlinSubmitRequest(BaseModel):
    merchant_id: str = Field(..., min_length=4, max_length=64)
    method: Literal["YAPE", "PLIN"]
    amount_pen: float = Field(..., gt=0)
    currency: str = Field(default="PEN", min_length=3, max_length=8)
    operation_code: str = Field(..., min_length=3, max_length=64)
    operation_minute_utc: str = Field(..., min_length=10, max_length=32)
    receiver_identifier: str = Field(..., min_length=4, max_length=64)
    voucher_object_key: str = Field(..., min_length=10, max_length=512)


class VerifyManualPaymentRequest(BaseModel):
    payment_id: str | None = Field(default=None, min_length=8, max_length=64)
    audit_notes: str | None = Field(default=None, max_length=500)


class PaymentVerificationResponse(BaseModel):
    schema_version: Literal["1.0.0"] = "1.0.0"
    payment_id: str
    idempotency_key: str
    merchant_id: str
    amount_pen: float
    currency: str
    method: Literal["CULQI", "YAPE", "PLIN"]
    status: Literal[
        "PENDING_MANUAL_REVIEW",
        "VERIFIED_MANUAL_HASH",
        "VERIFIED_AUTOMATIC",
        "FAILED",
        "DUPLICATE_VOUCHER_BLOCKED",
    ]
    culqi_event_id: str | None = None
    operation_hash: str | None = None
    voucher_object_key: str | None = None
    approved_by_user_id: str | None = None
    approved_at_utc: str | None = None
    created_at_utc: str
    audit_notes: str | None = None


class PresignVoucherRequest(BaseModel):
    merchant_id: str = Field(..., min_length=4, max_length=64)
    mime_type: str = Field(..., min_length=3, max_length=128)
    size_bytes: int = Field(..., gt=0)


class PresignVoucherResponse(BaseModel):
    upload_url: str
    object_key: str
    expires_in_seconds: int


class CmsCardItemUpdate(BaseModel):
    sku: str = Field(..., min_length=1, max_length=64)
    title: str = Field(..., min_length=1, max_length=180)
    kind: Literal["PRODUCT", "SERVICE"] = "PRODUCT"
    price_pen: float | None = Field(default=None, ge=0)
    available: bool = True


class CmsCardPatchRequest(BaseModel):
    business_name: str | None = Field(default=None, min_length=1, max_length=255)
    visibility: Literal["PUBLIC_PUBLISHED", "UNLISTED", "PRIVATE_DRAFT"] | None = None
    items: list[CmsCardItemUpdate] | None = None


class CmsCardSummary(BaseModel):
    card_id: str
    slug: str
    merchant_id: str
    business_name: str
    target_vertical: str
    routing_status: str
    visibility: str
    public_url: str
    items_count: int
    updated_at_utc: datetime


class CmsDiagnosticResponse(BaseModel):
    job_id: str
    merchant_id: str
    template_version: str
    automation_score: int
    maturity_level: str
    checklist: dict[str, bool]
    missing_channels: list[str]
    recommended_services: list[dict[str, Any]]
    partial_pen: float
    integral_pen: float
    created_at_utc: datetime


class CmsPaymentItem(PaymentVerificationResponse):
    voucher_presigned_url: str | None = None
    voucher_url_expires_in_seconds: int | None = None
