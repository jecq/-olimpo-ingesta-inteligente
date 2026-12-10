from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from v2.auth.roles import Role, UserStatus
from v2.db.session import create_db_engine, make_session_factory
from v2.models.deduplication import (
    DEFAULT_VERTICALS,
    normalize_e164,
    seed_default_verticals,
)
from v2.models.entities import UserAuth, VerticalRegistry

PENDING_SUB_PREFIX = "pending-google-sub:"


def bootstrap_admin(
    db: Session,
    *,
    email: str,
    google_sub: str | None = None,
    whatsapp: str | None = None,
) -> dict[str, Any]:
    """Registra o promueve al primer SUPER_ADMIN y valida los 10 verticales en vertical_registry."""
    clean_email = (email or "").strip().lower()
    if "@" not in clean_email or len(clean_email) < 5:
        raise ValueError(f"Email inválido para bootstrap SUPER_ADMIN: {email!r}")

    clean_sub = (google_sub or "").strip() or None
    norm_wa: str | None = None
    if whatsapp is not None and whatsapp.strip():
        norm_wa = normalize_e164(whatsapp)
        if not norm_wa:
            raise ValueError(
                f"Número WhatsApp inválido (requiere formato E.164 o móvil PE 9 dígitos): {whatsapp!r}"
            )

    user = db.scalar(select(UserAuth).where(func.lower(UserAuth.email) == clean_email))
    if user is None and clean_sub is not None:
        user = db.scalar(select(UserAuth).where(UserAuth.google_sub == clean_sub))

    if user is None:
        assigned_sub = clean_sub or f"{PENDING_SUB_PREFIX}{clean_email}"
        user = UserAuth(
            google_sub=assigned_sub,
            email=clean_email,
            role=Role.SUPER_ADMIN.value,
            status=UserStatus.ACTIVE.value,
            linked_whatsapp=norm_wa,
        )
        db.add(user)
        action = "created"
    else:
        user.email = clean_email
        user.role = Role.SUPER_ADMIN.value
        user.status = UserStatus.ACTIVE.value
        if clean_sub is not None:
            user.google_sub = clean_sub
        if norm_wa is not None:
            user.linked_whatsapp = norm_wa
        db.add(user)
        action = "updated"

    db.flush()

    seed_default_verticals(db)
    expected_codes = [code for code, _, _, _ in DEFAULT_VERTICALS]
    rows = db.scalars(
        select(VerticalRegistry).where(VerticalRegistry.vertical_code.in_(expected_codes))
    ).all()
    rows_by_code = {row.vertical_code: row for row in rows}
    reactivated = False
    for code in expected_codes:
        row = rows_by_code.get(code)
        if row is not None and not row.is_active:
            row.is_active = True
            db.add(row)
            reactivated = True

    if reactivated:
        db.flush()

    db.commit()
    db.refresh(user)

    active_codes = sorted(
        row.vertical_code
        for row in db.scalars(
            select(VerticalRegistry).where(
                VerticalRegistry.vertical_code.in_(expected_codes),
                VerticalRegistry.is_active.is_(True),
            )
        ).all()
    )

    return {
        "action": action,
        "user_id": user.id,
        "email": user.email,
        "role": user.role,
        "status": user.status,
        "google_sub": user.google_sub,
        "google_sub_pending": user.google_sub.startswith(PENDING_SUB_PREFIX),
        "linked_whatsapp": user.linked_whatsapp,
        "active_verticals_count": len(active_codes),
        "active_verticals": active_codes,
    }


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Alta idempotente del SUPER_ADMIN inicial y verificación de vertical_registry."
    )
    parser.add_argument("--email", required=True, help="Correo Google del SUPER_ADMIN.")
    parser.add_argument(
        "--google-sub",
        default=None,
        help="Claim 'sub' de Google OAuth (opcional; si se omite se vincula en el primer login).",
    )
    parser.add_argument(
        "--whatsapp",
        default=None,
        help="Teléfono WhatsApp en formato E.164 (opcional, ej. +51999888777).",
    )
    parser.add_argument(
        "--database-url",
        default=None,
        help="DATABASE_URL explícito (si se omite usa la variable de entorno).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    engine = create_db_engine(args.database_url)
    session_factory = make_session_factory(engine)
    try:
        with session_factory() as db:
            summary = bootstrap_admin(
                db,
                email=args.email,
                google_sub=args.google_sub,
                whatsapp=args.whatsapp,
            )
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0
    except (SQLAlchemyError, ValueError, RuntimeError) as exc:
        print(f"[bootstrap_admin] ERROR: {exc}", file=sys.stderr)
        return 1
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
