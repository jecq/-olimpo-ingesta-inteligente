from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from v2.api.deps import get_intake_dispatcher, get_r2_service
from v2.api.schemas import (
    CommitIntakeRequest,
    CommitIntakeResponse,
    DiagnosticAuditSummary,
    JobStatusResponse,
    PresignIntakeRequest,
    PresignIntakeResponse,
    ProvisioningEventSummary,
    WhatsAppPrefilterRequest,
)
from v2.auth.rbac import (
    assert_job_access,
    get_current_user,
    require_role,
    verify_linked_whatsapp_sender,
)
from v2.auth.roles import Role
from v2.config import get_settings
from v2.db.session import get_db
from v2.models.entities import (
    DiagnosticAudit,
    IngestionJob,
    ProvisioningEvent,
    UserAuth,
)
from v2.services.r2.client import R2ServiceProtocol

router = APIRouter(prefix="/api/v2/intake", tags=["Intake v2"])

IMAGE_MIME_TO_EXT = {
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}

CATALOG_MIME_TO_EXT = {
    "application/pdf": "pdf",
    "application/vnd.ms-excel": "xls",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
    "text/csv": "csv",
}

MAX_IMAGE_BYTES = 15 * 1024 * 1024
MAX_CATALOG_BYTES = 25 * 1024 * 1024


@router.post("/whatsapp/prefilter", status_code=status.HTTP_200_OK)
async def prefilter_whatsapp_sender(
    payload: WhatsAppPrefilterRequest,
    db: Annotated[Session, Depends(get_db)],
    _caller: Annotated[
        UserAuth,
        Depends(require_role(Role.CANAL_REMOTO_VERIFICADO, Role.SUPER_ADMIN)),
    ],
) -> dict[str, str]:
    linked_user = verify_linked_whatsapp_sender(db, payload.sender_whatsapp_e164)
    return {
        "status": "ALLOWED",
        "user_id": linked_user.id,
        "role": linked_user.role,
        "linked_whatsapp": linked_user.linked_whatsapp or "",
    }


@router.post("/presign", response_model=PresignIntakeResponse, status_code=status.HTTP_200_OK)
async def presign_intake_upload(
    payload: PresignIntakeRequest,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[
        UserAuth,
        Depends(
            require_role(
                Role.VENDEDOR_CAMPO,
                Role.SUPERVISOR_ZONA,
                Role.CANAL_REMOTO_VERIFICADO,
                Role.SUPER_ADMIN,
            )
        ),
    ],
    r2: Annotated[R2ServiceProtocol, Depends(get_r2_service)],
) -> PresignIntakeResponse:
    if payload.channel == "WHATSAPP_VERIFIED" or payload.sender_whatsapp_e164:
        verify_linked_whatsapp_sender(db, payload.sender_whatsapp_e164 or "")

    mime = payload.mime_type.strip().lower()
    if payload.asset_type == "CATALOG_FILE":
        allowed_mimes = {**CATALOG_MIME_TO_EXT, **IMAGE_MIME_TO_EXT}
        max_bytes = MAX_CATALOG_BYTES
    else:
        allowed_mimes = IMAGE_MIME_TO_EXT
        max_bytes = MAX_IMAGE_BYTES

    if mime not in allowed_mimes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"MIME no permitido para {payload.asset_type}: {mime}.",
        )

    if payload.size_bytes > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Archivo excede el límite máximo permitido ({max_bytes // (1024 * 1024)} MB).",
        )

    settings = get_settings()
    ttl = min(300, max(1, settings.r2_presign_ttl_seconds))
    job_id = str(uuid.uuid4())
    ext = allowed_mimes[mime]
    object_key = f"raw/{current_user.id}/{job_id}.{ext}"

    upload_url = r2.generate_presigned_put(object_key, mime, ttl_seconds=ttl)
    return PresignIntakeResponse(
        job_id=job_id,
        upload_url=upload_url,
        object_key=object_key,
        expires_in_seconds=ttl,
    )


@router.post(
    "/commit",
    response_model=CommitIntakeResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def commit_intake_job(
    payload: CommitIntakeRequest,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[
        UserAuth,
        Depends(
            require_role(
                Role.VENDEDOR_CAMPO,
                Role.SUPERVISOR_ZONA,
                Role.CANAL_REMOTO_VERIFICADO,
                Role.SUPER_ADMIN,
            )
        ),
    ],
    r2: Annotated[R2ServiceProtocol, Depends(get_r2_service)],
    dispatcher: Annotated[Callable[[str], None], Depends(get_intake_dispatcher)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> CommitIntakeResponse:
    idem = (idempotency_key or "").strip()
    if len(idem) < 8:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Header 'Idempotency-Key' obligatorio (mínimo 8 caracteres).",
        )

    existing = db.scalar(select(IngestionJob).where(IngestionJob.idempotency_key == idem))
    if existing is not None:
        return CommitIntakeResponse(
            job_id=existing.id,
            status=existing.status,
            queue="q_intake_realtime",
            idempotency_key=existing.idempotency_key,
        )

    if not payload.object_key.startswith("raw/"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="object_key debe residir obligatoriamente en el prefijo privado 'raw/*'.",
        )

    if not r2.object_exists(payload.object_key):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="El objeto no existe en R2 privado; sube el archivo vía URL firmada antes de hacer commit.",
        )

    job_id = (payload.job_id or "").strip() or str(uuid.uuid4())
    new_job = IngestionJob(
        id=job_id,
        user_id=current_user.id,
        idempotency_key=idem,
        asset_type=payload.asset_type,
        status="QUEUED",
        r2_raw_key=payload.object_key,
        zone_id=(payload.zone_id or "").strip() or current_user.zone_id,
    )

    try:
        db.add(new_job)
        db.commit()
    except IntegrityError:
        db.rollback()
        winner = db.scalar(select(IngestionJob).where(IngestionJob.idempotency_key == idem))
        if winner is None:
            raise
        return CommitIntakeResponse(
            job_id=winner.id,
            status=winner.status,
            queue="q_intake_realtime",
            idempotency_key=winner.idempotency_key,
        )

    dispatcher(new_job.id)
    return CommitIntakeResponse(
        job_id=new_job.id,
        status=new_job.status,
        queue="q_intake_realtime",
        idempotency_key=new_job.idempotency_key,
    )


@router.get("/jobs/{job_id}", response_model=JobStatusResponse, status_code=status.HTTP_200_OK)
async def get_intake_job(
    job_id: str,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[UserAuth, Depends(get_current_user)],
) -> JobStatusResponse:
    job = db.get(IngestionJob, job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job de ingesta no encontrado.",
        )

    assert_job_access(current_user, job)
    audit_row = db.scalar(select(DiagnosticAudit).where(DiagnosticAudit.job_id == job.id))
    prov_row = db.scalar(
        select(ProvisioningEvent).where(ProvisioningEvent.job_id == job.id)
    )

    return JobStatusResponse(
        job_id=job.id,
        user_id=job.user_id,
        asset_type=job.asset_type,
        status=job.status,
        r2_raw_key=job.r2_raw_key,
        zone_id=job.zone_id,
        merchant_id=job.merchant_id,
        rejection_reason=job.rejection_reason,
        result_payload=job.result_payload,
        diagnostic_audit=(
            DiagnosticAuditSummary(
                template_version=audit_row.template_version,
                automation_score=audit_row.automation_score,
                maturity_level=audit_row.maturity_level,
                missing_channels=audit_row.missing_channels_json,
                recommended_services=audit_row.recommended_services_json,
                partial_pen=float(audit_row.partial_pen),
                integral_pen=float(audit_row.integral_pen),
            )
            if audit_row is not None
            else None
        ),
        provisioning_event=(
            ProvisioningEventSummary(
                event_id=prov_row.event_id,
                target_vertical=prov_row.target_vertical,
                routing_mode=prov_row.routing_mode,
                delivery_status=prov_row.delivery_status,
                http_status_code=prov_row.http_status_code,
                external_tenant_id=prov_row.external_tenant_id,
                scheduled_for_utc=prov_row.scheduled_for_utc,
                attempts=prov_row.attempts,
            )
            if prov_row is not None
            else None
        ),
        created_at_utc=job.created_at_utc,
        updated_at_utc=job.updated_at_utc,
    )
