from __future__ import annotations

import copy
import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any

import jsonschema
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from v2.api.deps import get_r2_service
from v2.api.routes.payments import _to_iso_utc
from v2.api.schemas import (
    CmsCardPatchRequest,
    CmsCardSummary,
    CmsDiagnosticResponse,
    CmsPaymentItem,
)
from v2.auth.rbac import assert_merchant_access, require_role
from v2.auth.roles import Role
from v2.config import get_settings
from v2.db.session import get_db
from v2.models.deduplication import normalize_business_name
from v2.models.entities import (
    DiagnosticAudit,
    MerchantMaster,
    PaymentVerification,
    SmartCard,
    UserAuth,
    utc_now,
)
from v2.services.r2.client import R2ServiceProtocol

router = APIRouter(prefix="/api/v2/cms", tags=["Merchant CMS v2"])

SCHEMAS_DIR = Path(__file__).resolve().parents[3] / "schemas" / "v2"


@lru_cache(maxsize=2)
def _smart_card_schema() -> dict[str, Any]:
    return json.loads((SCHEMAS_DIR / "SmartCardAssetContract.v2.schema.json").read_text(encoding="utf-8"))


def _sanitize_card_contract(contract: dict[str, Any]) -> dict[str, Any]:
    sanitized = copy.deepcopy(contract)
    media = sanitized.get("media")
    if isinstance(media, dict):
        media.pop("raw_source_ref", None)
    return sanitized


def _list_accessible_merchant_ids(db: Session, user: UserAuth) -> list[str] | None:
    """Devuelve `None` si SUPER_ADMIN (todos), o lista de `merchant_id` accesibles."""
    if user.role == Role.SUPER_ADMIN.value:
        return None
    if user.role == Role.SUPERVISOR_ZONA.value:
        if not user.zone_id:
            return []
        return list(
            db.scalars(select(MerchantMaster.id).where(MerchantMaster.zone_id == user.zone_id)).all()
        )
    if user.role == Role.COMERCIANTE_TITULAR.value:
        ids = set(
            db.scalars(
                select(MerchantMaster.id).where(MerchantMaster.owner_user_id == user.id)
            ).all()
        )
        if user.merchant_id:
            ids.add(user.merchant_id)
        return list(ids)
    return []


def _load_card_and_merchant(db: Session, slug: str) -> tuple[SmartCard, MerchantMaster]:
    card = db.scalar(select(SmartCard).where(SmartCard.slug == slug.strip()))
    if card is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tarjeta inteligente no encontrada.",
        )
    merchant = db.get(MerchantMaster, card.merchant_id)
    if merchant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Comercio asociado no encontrado.",
        )
    return card, merchant


@router.get("/cards", response_model=list[CmsCardSummary], status_code=status.HTTP_200_OK)
async def list_cms_cards(
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[
        UserAuth,
        Depends(require_role(Role.COMERCIANTE_TITULAR, Role.SUPERVISOR_ZONA, Role.SUPER_ADMIN)),
    ],
) -> list[CmsCardSummary]:
    merchant_ids = _list_accessible_merchant_ids(db, current_user)
    stmt = select(SmartCard).order_by(SmartCard.updated_at_utc.desc())
    if merchant_ids is not None:
        if not merchant_ids:
            return []
        stmt = stmt.where(SmartCard.merchant_id.in_(merchant_ids))

    cards = list(db.scalars(stmt).all())
    summaries: list[CmsCardSummary] = []
    for card in cards:
        payload = card.contract_payload_json or {}
        merchant_info = payload.get("merchant") or {}
        items_list = payload.get("items") or []
        summaries.append(
            CmsCardSummary(
                card_id=card.card_id,
                slug=card.slug,
                merchant_id=card.merchant_id,
                business_name=str(merchant_info.get("name") or "Comercio"),
                target_vertical=card.target_vertical,
                routing_status=card.routing_status,
                visibility=card.visibility,
                public_url=card.public_url,
                items_count=len(items_list),
                updated_at_utc=card.updated_at_utc,
            )
        )
    return summaries


@router.patch("/cards/{slug}", status_code=status.HTTP_200_OK)
async def patch_cms_card(
    slug: str,
    payload: CmsCardPatchRequest,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[
        UserAuth,
        Depends(require_role(Role.COMERCIANTE_TITULAR, Role.SUPER_ADMIN)),
    ],
) -> dict[str, Any]:
    card, merchant = _load_card_and_merchant(db, slug)
    assert_merchant_access(current_user, merchant, require_owner_for_write=True)

    updated_contract = copy.deepcopy(card.contract_payload_json)
    if payload.business_name is not None:
        clean_name = payload.business_name.strip()
        merchant.business_name = clean_name
        merchant.normalized_name = normalize_business_name(clean_name)
        updated_contract.setdefault("merchant", {})["name"] = clean_name

    if payload.visibility is not None:
        card.visibility = payload.visibility
        updated_contract["visibility"] = payload.visibility

    if payload.items is not None:
        existing_by_sku = {
            str(item.get("sku")): item
            for item in (updated_contract.get("items") or [])
            if isinstance(item, dict) and item.get("sku")
        }
        new_items: list[dict[str, Any]] = []
        for item_upd in payload.items:
            prev = existing_by_sku.get(item_upd.sku, {})
            new_items.append(
                {
                    "sku": item_upd.sku,
                    "title": item_upd.title.strip(),
                    "kind": item_upd.kind,
                    "price_pen": item_upd.price_pen,
                    "image_url": prev.get("image_url"),
                    "is_real_product_crop": bool(prev.get("is_real_product_crop", False)),
                    "available": item_upd.available,
                }
            )
        updated_contract["items"] = new_items

    try:
        jsonschema.validate(instance=updated_contract, schema=_smart_card_schema())
    except jsonschema.ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Edición rechazada por contrato SmartCardAssetContract v2.0: {exc.message}",
        ) from exc

    now = utc_now()
    card.contract_payload_json = updated_contract
    card.updated_at_utc = now
    merchant.updated_at_utc = now
    db.add(card)
    db.add(merchant)
    db.commit()
    return _sanitize_card_contract(updated_contract)


@router.get(
    "/cards/{slug}/diagnostic",
    response_model=CmsDiagnosticResponse,
    status_code=status.HTTP_200_OK,
)
async def get_cms_card_diagnostic(
    slug: str,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[
        UserAuth,
        Depends(require_role(Role.COMERCIANTE_TITULAR, Role.SUPERVISOR_ZONA, Role.SUPER_ADMIN)),
    ],
) -> CmsDiagnosticResponse:
    card, merchant = _load_card_and_merchant(db, slug)
    assert_merchant_access(current_user, merchant, require_owner_for_write=False)

    audit = db.scalar(
        select(DiagnosticAudit)
        .where(DiagnosticAudit.job_id == card.job_id)
        .order_by(DiagnosticAudit.created_at_utc.desc())
    )
    if audit is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Diagnóstico digital no disponible para esta tarjeta.",
        )

    return CmsDiagnosticResponse(
        job_id=audit.job_id,
        merchant_id=audit.merchant_id,
        template_version=audit.template_version,
        automation_score=audit.automation_score,
        maturity_level=audit.maturity_level,
        checklist=audit.checklist_json,
        missing_channels=audit.missing_channels_json,
        recommended_services=audit.recommended_services_json,
        partial_pen=float(audit.partial_pen),
        integral_pen=float(audit.integral_pen),
        created_at_utc=audit.created_at_utc,
    )


@router.get("/payments", response_model=list[CmsPaymentItem], status_code=status.HTTP_200_OK)
async def list_cms_payments(
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[
        UserAuth,
        Depends(require_role(Role.COMERCIANTE_TITULAR, Role.SUPERVISOR_ZONA, Role.SUPER_ADMIN)),
    ],
    r2: Annotated[R2ServiceProtocol, Depends(get_r2_service)],
    merchant_id: Annotated[str | None, Query()] = None,
) -> list[CmsPaymentItem]:
    if merchant_id:
        merchant = db.get(MerchantMaster, merchant_id.strip())
        if merchant is not None:
            assert_merchant_access(current_user, merchant, require_owner_for_write=False)
        elif (
            current_user.role != Role.SUPER_ADMIN.value
            and current_user.merchant_id != merchant_id.strip()
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No tienes permiso para consultar pagos de este comercio.",
            )
        stmt = (
            select(PaymentVerification)
            .where(PaymentVerification.merchant_id == merchant_id.strip())
            .order_by(PaymentVerification.created_at_utc.desc())
        )
    else:
        accessible_ids = _list_accessible_merchant_ids(db, current_user)
        stmt = select(PaymentVerification).order_by(PaymentVerification.created_at_utc.desc())
        if accessible_ids is not None:
            if not accessible_ids:
                return []
            stmt = stmt.where(PaymentVerification.merchant_id.in_(accessible_ids))

    rows = list(db.scalars(stmt).all())
    ttl = min(300, max(1, get_settings().r2_presign_ttl_seconds))
    items: list[CmsPaymentItem] = []

    for row in rows:
        presigned_url: str | None = None
        url_ttl: int | None = None
        if row.voucher_object_key and row.voucher_object_key.startswith("vouchers/"):
            presigned_url = r2.generate_presigned_get(row.voucher_object_key, ttl_seconds=ttl)
            url_ttl = ttl

        items.append(
            CmsPaymentItem(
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
                voucher_presigned_url=presigned_url,
                voucher_url_expires_in_seconds=url_ttl,
            )
        )

    return items
