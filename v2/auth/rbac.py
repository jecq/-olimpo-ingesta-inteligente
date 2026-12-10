from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from v2.auth.google_jwt import GoogleJWKSVerifier
from v2.auth.roles import Role, UserStatus
from v2.config import get_settings
from v2.db.session import get_db
from v2.models.deduplication import normalize_e164
from v2.models.entities import IngestionJob, MerchantMaster, UserAuth

_bearer_scheme = HTTPBearer(auto_error=False)
_default_verifier: GoogleJWKSVerifier | None = None


async def get_google_verifier() -> GoogleJWKSVerifier:
    global _default_verifier
    if _default_verifier is None:
        settings = get_settings()
        _default_verifier = GoogleJWKSVerifier(
            client_id=settings.google_client_id,
            jwks_url=settings.google_jwks_url,
            cache_ttl_seconds=settings.jwks_cache_ttl_seconds,
        )
    return _default_verifier


async def _extract_bearer_token(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)] = None,
) -> str:
    if credentials is not None and credentials.scheme.lower() == "bearer" and credentials.credentials:
        return credentials.credentials
    auth_header = request.headers.get("Authorization", "")
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        if token:
            return token
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Autenticación requerida: envía un token Google Bearer válido.",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_user(
    token: Annotated[str, Depends(_extract_bearer_token)],
    db: Annotated[Session, Depends(get_db)],
    verifier: Annotated[GoogleJWKSVerifier, Depends(get_google_verifier)],
) -> UserAuth:
    claims = verifier.verify_id_token(token)
    google_sub = str(claims.get("sub", "")).strip()
    if not google_sub:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token Google sin claim 'sub'.",
        )

    user = db.scalar(select(UserAuth).where(UserAuth.google_sub == google_sub))
    if user is None:
        verified_email = str(claims.get("email", "")).strip().lower()
        if verified_email and claims.get("email_verified") is True:
            candidate = db.scalar(
                select(UserAuth).where(func.lower(UserAuth.email) == verified_email)
            )
            if candidate is not None and candidate.google_sub.startswith("pending-google-sub:"):
                candidate.google_sub = google_sub
                db.add(candidate)
                db.commit()
                db.refresh(candidate)
                user = candidate
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Usuario no registrado o sin acceso asignado en OLIMPO-INGESTA-V2.",
        )

    if user.status != UserStatus.ACTIVE.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cuenta suspendida o inactiva. Contacta al administrador.",
        )

    return user


def require_role(*allowed_roles: Role | str) -> Callable[[UserAuth], Awaitable[UserAuth]]:
    allowed = {r.value if isinstance(r, Role) else str(r) for r in allowed_roles}

    async def _dependency(
        current_user: Annotated[UserAuth, Depends(get_current_user)],
    ) -> UserAuth:
        if current_user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Tu rol no tiene permisos para ejecutar esta operación.",
            )
        return current_user

    return _dependency


def assert_job_access(current_user: UserAuth, job: IngestionJob) -> None:
    """Propiedad estricta de recurso: dueño del job, SUPERVISOR_ZONA de la misma zona o SUPER_ADMIN."""
    if current_user.role == Role.SUPER_ADMIN.value:
        return
    if job.user_id == current_user.id:
        return
    if (
        current_user.role == Role.SUPERVISOR_ZONA.value
        and current_user.zone_id
        and job.zone_id
        and current_user.zone_id == job.zone_id
    ):
        return

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="No tienes permiso para acceder a este job de ingesta.",
    )


def assert_merchant_access(
    current_user: UserAuth,
    merchant: MerchantMaster,
    *,
    require_owner_for_write: bool = False,
) -> None:
    """Propiedad estricta de comercio para CMS y vouchers privados."""
    if current_user.role == Role.SUPER_ADMIN.value:
        return

    if current_user.role == Role.COMERCIANTE_TITULAR.value and (
        merchant.owner_user_id == current_user.id
        or (current_user.merchant_id and current_user.merchant_id == merchant.id)
    ):
        return

    if (
        not require_owner_for_write
        and current_user.role == Role.SUPERVISOR_ZONA.value
        and current_user.zone_id
        and merchant.zone_id
        and current_user.zone_id == merchant.zone_id
    ):
        return

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="No tienes permiso para gestionar o consultar este comercio.",
    )


def verify_linked_whatsapp_sender(db: Session, phone_raw: str) -> UserAuth:
    """Pre-filtro estricto WhatsApp/n8n antes de descargar medios o encolar IA."""
    phone_e164 = normalize_e164(phone_raw)
    if not phone_e164:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "UNREGISTERED_SENDER",
                "message": (
                    "Tu número de WhatsApp no tiene formato E.164 válido o no está vinculado. "
                    "Regístrate e inicia sesión con Google en el portal de eOlimpo para vincularlo."
                ),
            },
        )

    user = db.scalar(select(UserAuth).where(UserAuth.linked_whatsapp == phone_e164))
    if user is None or user.status != UserStatus.ACTIVE.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "UNREGISTERED_SENDER",
                "whatsapp_e164": phone_e164,
                "message": (
                    "Tu número de WhatsApp aún no está vinculado a una cuenta activa de eOlimpo. "
                    "Regístrate con tu cuenta Google y vincula este número para enviar tarjetas."
                ),
            },
        )
    return user
