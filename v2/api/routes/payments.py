from __future__ import annotations

import hashlib
import hmac
import logging
import re
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from v2.api.deps import get_r2_service
from v2.api.schemas import (
    CulqiWebhookPayload,
    PaymentVerificationResponse,
    PresignVoucherRequest,
    PresignVoucherResponse,
    VerifyManualPaymentRequest,
    YapePlinSubmitRequest,
)
from v2.auth.rbac import require_role
from v2.auth.roles import Role
from v2.config import get_settings
from v2.db.session import get_db
from v2.models.entities import MerchantMaster, PaymentVerification, UserAuth, utc_now
from v2.services.r2.client import R2ServiceProtocol

VOUCHER_MIME_TO_EXT = {
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}
MAX_VOUCHER_BYTES = 15 * 1024 * 1024

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v2/payments", tags=["Payments Anti-Fraud v2"])


def _to_iso_utc(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _serialize_payment(row: PaymentVerification) -> PaymentVerificationResponse:
    return PaymentVerificationResponse(
        schema_version="1.0.0",
        payment_id=row.id,
        idempotency_key=row.idempotency_key,
        merchant_id=row.merchant_id,
        amount_pen=float(row.amount_pen),
        currency=row.currency,
        method=row.method,  # type: ignore[arg-type]
        status=row.status,  # type: ignore[arg-type]
        culqi_event_id=row.culqi_event_id,
        operation_hash=row.operation_hash,
        voucher_object_key=row.voucher_object_key,
        approved_by_user_id=row.approved_by_user_id,
        approved_at_utc=_to_iso_utc(row.approved_at_utc),
        created_at_utc=_to_iso_utc(row.created_at_utc) or "",
        audit_notes=row.audit_notes,
    )


def compute_operation_hash(
    *,
    provider: str,
    operation_code: str,
    amount_pen: float,
    operation_minute_utc: str,
    receiver_identifier: str,
) -> str:
    """Hash SHA-256 anti-reutilización para vouchers Yape/Plin."""
    norm_provider = provider.strip().upper()
    norm_code = re.sub(r"[^A-Z0-9]+", "", operation_code.strip().upper())
    exact_amount = f"{Decimal(str(amount_pen)):.2f}"
    norm_minute = operation_minute_utc.strip()[:16]
    norm_receiver = re.sub(r"\s+", "", receiver_identifier.strip().upper())

    raw = f"{norm_provider}|{norm_code}|{exact_amount}|{norm_minute}|{norm_receiver}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _verify_culqi_hmac(raw_body: bytes, signature_header: str | None, secret: str) -> None:
    if not secret:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="CULQI_WEBHOOK_SECRET no configurado.",
        )
    if not signature_header:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Firma HMAC de Culqi ausente.",
        )

    provided = signature_header.strip()
    if provided.lower().startswith("sha256="):
        provided = provided[7:].strip()

    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected.lower(), provided.lower()):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Firma HMAC de Culqi inválida.",
        )


@router.post(
    "/culqi/webhook",
    response_model=PaymentVerificationResponse,
    status_code=status.HTTP_200_OK,
)
async def culqi_webhook_receiver(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    x_culqi_signature: Annotated[str | None, Header(alias="X-Culqi-Signature")] = None,
) -> PaymentVerificationResponse:
    raw_body = await request.body()
    secret = get_settings().culqi_webhook_secret.strip()
    _verify_culqi_hmac(raw_body, x_culqi_signature, secret)

    payload = CulqiWebhookPayload.model_validate_json(raw_body)
    if payload.currency.strip().upper() != "PEN":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Solo se admiten liquidaciones en moneda PEN.",
        )

    existing_by_event = db.scalar(
        select(PaymentVerification).where(
            PaymentVerification.culqi_event_id == payload.culqi_event_id
        )
    )
    if existing_by_event is not None:
        return _serialize_payment(existing_by_event)

    existing_by_idem = db.scalar(
        select(PaymentVerification).where(
            PaymentVerification.idempotency_key == payload.idempotency_key
        )
    )
    if existing_by_idem is not None:
        return _serialize_payment(existing_by_idem)

    record = PaymentVerification(
        idempotency_key=payload.idempotency_key,
        merchant_id=payload.merchant_id,
        method="CULQI",
        amount_pen=Decimal(f"{payload.amount_pen:.2f}"),
        currency="PEN",
        status="VERIFIED_AUTOMATIC",
        culqi_event_id=payload.culqi_event_id,
        approved_at_utc=utc_now(),
        audit_notes=f"Culqi webhook verificado ({payload.event_type}).",
    )
    try:
        db.add(record)
        db.commit()
    except IntegrityError:
        db.rollback()
        winner = db.scalar(
            select(PaymentVerification).where(
                PaymentVerification.culqi_event_id == payload.culqi_event_id
            )
        )
        if winner is not None:
            return _serialize_payment(winner)
        raise

    return _serialize_payment(record)


@router.post(
    "/yape-plin/presign-voucher",
    response_model=PresignVoucherResponse,
    status_code=status.HTTP_200_OK,
)
async def presign_yape_plin_voucher(
    payload: PresignVoucherRequest,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[
        UserAuth,
        Depends(
            require_role(
                Role.VENDEDOR_CAMPO,
                Role.SUPERVISOR_ZONA,
                Role.COMERCIANTE_TITULAR,
                Role.SUPER_ADMIN,
            )
        ),
    ],
    r2: Annotated[R2ServiceProtocol, Depends(get_r2_service)],
) -> PresignVoucherResponse:
    if current_user.role == Role.COMERCIANTE_TITULAR.value:
        merchant = db.get(MerchantMaster, payload.merchant_id)
        owns_by_user = merchant is not None and merchant.owner_user_id == current_user.id
        owns_by_claim = current_user.merchant_id == payload.merchant_id
        if not (owns_by_user or owns_by_claim):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No puedes emitir URLs de voucher para otro comercio.",
            )

    mime = payload.mime_type.strip().lower()
    if mime not in VOUCHER_MIME_TO_EXT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"MIME no permitido para comprobantes: {mime}.",
        )
    if payload.size_bytes > MAX_VOUCHER_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="El comprobante excede el límite de 15 MB.",
        )

    ttl = min(300, max(1, get_settings().r2_presign_ttl_seconds))
    ext = VOUCHER_MIME_TO_EXT[mime]
    object_key = f"vouchers/{payload.merchant_id}/{uuid.uuid4()}.{ext}"
    upload_url = r2.generate_presigned_put(object_key, mime, ttl_seconds=ttl)
    return PresignVoucherResponse(
        upload_url=upload_url,
        object_key=object_key,
        expires_in_seconds=ttl,
    )


@router.post(
    "/yape-plin/submit",
    response_model=PaymentVerificationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def submit_yape_plin_voucher(
    payload: YapePlinSubmitRequest,
    db: Annotated[Session, Depends(get_db)],
    _caller: Annotated[
        UserAuth,
        Depends(
            require_role(
                Role.VENDEDOR_CAMPO,
                Role.SUPERVISOR_ZONA,
                Role.COMERCIANTE_TITULAR,
                Role.SUPER_ADMIN,
            )
        ),
    ],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> PaymentVerificationResponse:
    idem = (idempotency_key or "").strip()
    if len(idem) < 8:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Header 'Idempotency-Key' obligatorio (mínimo 8 caracteres).",
        )

    if payload.currency.strip().upper() != "PEN":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Solo se admiten comprobantes en PEN.",
        )

    if not payload.voucher_object_key.startswith("vouchers/"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El voucher Yape/Plin debe residir en el prefijo privado 'vouchers/*'.",
        )

    op_hash = compute_operation_hash(
        provider=payload.method,
        operation_code=payload.operation_code,
        amount_pen=payload.amount_pen,
        operation_minute_utc=payload.operation_minute_utc,
        receiver_identifier=payload.receiver_identifier,
    )

    existing_hash = db.scalar(
        select(PaymentVerification).where(PaymentVerification.operation_hash == op_hash)
    )
    if existing_hash is not None:
        if existing_hash.idempotency_key == idem:
            return _serialize_payment(existing_hash)
        logger.warning(
            "Intento de reutilización de comprobante detectado | merchant_id=%s | op_hash=%s",
            payload.merchant_id,
            op_hash,
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "status": "DUPLICATE_VOUCHER_BLOCKED",
                "operation_hash": op_hash,
                "message": "Este comprobante Yape/Plin ya fue registrado previamente y quedó bloqueado.",
            },
        )

    existing_idem = db.scalar(
        select(PaymentVerification).where(PaymentVerification.idempotency_key == idem)
    )
    if existing_idem is not None:
        return _serialize_payment(existing_idem)

    record = PaymentVerification(
        idempotency_key=idem,
        merchant_id=payload.merchant_id,
        method=payload.method,
        amount_pen=Decimal(f"{payload.amount_pen:.2f}"),
        currency="PEN",
        status="PENDING_MANUAL_REVIEW",
        operation_hash=op_hash,
        voucher_object_key=payload.voucher_object_key,
    )
    db.add(record)
    db.commit()
    return _serialize_payment(record)


def _execute_manual_verification(
    *,
    payment_id: str,
    audit_notes: str | None,
    current_user,
    db: Session,
) -> PaymentVerificationResponse:
    payment = db.get(PaymentVerification, payment_id)
    if payment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Registro de pago no encontrado.",
        )

    if (
        current_user.role == Role.COMERCIANTE_TITULAR.value
        and current_user.merchant_id != payment.merchant_id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo el titular del comercio propietario puede aprobar este comprobante.",
        )

    if payment.method not in ("YAPE", "PLIN"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La aprobación manual solo aplica a comprobantes YAPE o PLIN.",
        )

    if not payment.operation_hash or not payment.voucher_object_key:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El comprobante carece de operation_hash o voucher privado.",
        )

    payment.status = "VERIFIED_MANUAL_HASH"
    payment.approved_by_user_id = current_user.id
    payment.approved_at_utc = utc_now()
    if audit_notes:
        payment.audit_notes = audit_notes
    db.add(payment)
    db.commit()
    return _serialize_payment(payment)


@router.post(
    "/{payment_id}/verify-manual",
    response_model=PaymentVerificationResponse,
    status_code=status.HTTP_200_OK,
)
async def verify_manual_payment_by_path(
    payment_id: str,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[
        UserAuth, Depends(require_role(Role.COMERCIANTE_TITULAR, Role.SUPER_ADMIN))
    ],
    payload: VerifyManualPaymentRequest | None = None,
) -> PaymentVerificationResponse:
    return _execute_manual_verification(
        payment_id=payment_id,
        audit_notes=payload.audit_notes if payload else None,
        current_user=current_user,
        db=db,
    )


@router.post(
    "/verify-manual",
    response_model=PaymentVerificationResponse,
    status_code=status.HTTP_200_OK,
)
async def verify_manual_payment_by_body(
    payload: VerifyManualPaymentRequest,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[
        UserAuth, Depends(require_role(Role.COMERCIANTE_TITULAR, Role.SUPER_ADMIN))
    ],
) -> PaymentVerificationResponse:
    if not payload.payment_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Se requiere 'payment_id' para la verificación manual.",
        )
    return _execute_manual_verification(
        payment_id=payload.payment_id,
        audit_notes=payload.audit_notes,
        current_user=current_user,
        db=db,
    )
