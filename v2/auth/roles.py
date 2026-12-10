from __future__ import annotations

from enum import Enum


class Role(str, Enum):
    """Roles RBAC autorizados (fuente de verdad en Auth & RBAC Zero-Trust)."""

    SUPER_ADMIN = "SUPER_ADMIN"
    SUPERVISOR_ZONA = "SUPERVISOR_ZONA"
    VENDEDOR_CAMPO = "VENDEDOR_CAMPO"
    COMERCIANTE_TITULAR = "COMERCIANTE_TITULAR"
    CANAL_REMOTO_VERIFICADO = "CANAL_REMOTO_VERIFICADO"


class UserStatus(str, Enum):
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"
