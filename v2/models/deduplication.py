from __future__ import annotations

import re
import unicodedata

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from v2.models.entities import MerchantMaster, VerticalRegistry, utc_now
from v2.models.types import haversine_meters, make_wkt_point

DEFAULT_VERTICALS: list[tuple[str, str, bool, str]] = [
    ("OptiAbarrotes", "https://api.olimpoenterprise.space/hooks/optiabarrotes", True, "IMMEDIATE"),
    ("OptiClean", "https://api.olimpoenterprise.space/hooks/opticlean", True, "IMMEDIATE"),
    ("OptiHuevos", "https://api.olimpoenterprise.space/hooks/optihuevos", True, "IMMEDIATE"),
    ("OptiZapatos", "https://api.olimpoenterprise.space/hooks/optizapatos", True, "IMMEDIATE"),
    ("OptiGastro", "https://api.olimpoenterprise.space/hooks/optigastro", True, "IMMEDIATE"),
    ("OptiSalud", "https://api.olimpoenterprise.space/hooks/optisalud", True, "IMMEDIATE"),
    ("OptiBelleza", "https://api.olimpoenterprise.space/hooks/optibelleza", True, "IMMEDIATE"),
    ("OptiModa", "https://api.olimpoenterprise.space/hooks/optimoda", True, "IMMEDIATE"),
    ("OptiTech", "https://api.olimpoenterprise.space/hooks/optitech", True, "IMMEDIATE"),
    ("PENDING_LABS", "https://labs.olimpoenterprise.space/hooks/new-vertical", True, "DEFERRED_LABS"),
]


def normalize_business_name(name: str) -> str:
    """Normaliza razón/nombre comercial (sin tildes, minúsculas, espacios colapsados)."""
    cleaned = unicodedata.normalize("NFKD", (name or "").strip())
    ascii_only = "".join(ch for ch in cleaned if not unicodedata.combining(ch))
    alnum = re.sub(r"[^a-zA-Z0-9\s]+", " ", ascii_only.lower())
    return re.sub(r"\s+", " ", alnum).strip()


def normalize_e164(phone: str | None) -> str | None:
    """Normaliza números telefónicos a formato E.164 (por defecto prefijo Perú +51 si 9 dígitos)."""
    if not phone:
        return None
    raw = phone.strip()
    digits = re.sub(r"\D+", "", raw)
    if not digits:
        return None
    if raw.startswith("+") and 7 <= len(digits) <= 15:
        return f"+{digits}"
    if len(digits) == 9 and digits.startswith("9"):
        return f"+51{digits}"
    if 7 <= len(digits) <= 15:
        return f"+{digits}"
    return None


def seed_default_verticals(db: Session) -> None:
    """Garantiza la existencia de los 9 verticales activos y PENDING_LABS en vertical_registry."""
    existing = set(db.scalars(select(VerticalRegistry.vertical_code)).all())
    added = False
    for code, webhook_url, is_active, routing_mode in DEFAULT_VERTICALS:
        if code not in existing:
            db.add(
                VerticalRegistry(
                    vertical_code=code,
                    webhook_url=webhook_url,
                    is_active=is_active,
                    routing_mode=routing_mode,
                )
            )
            added = True
    if added:
        db.commit()


def _find_nearby_merchant(
    db: Session,
    *,
    lat: float,
    lng: float,
    radius_meters: float = 50.0,
) -> MerchantMaster | None:
    dialect_name = db.bind.dialect.name if db.bind is not None else "sqlite"
    if dialect_name == "postgresql":
        row = db.execute(
            text(
                """
                SELECT id
                FROM merchants_master
                WHERE geo IS NOT NULL
                  AND ST_DWithin(
                    geo,
                    ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography,
                    :radius_m
                  )
                LIMIT 1
                """
            ),
            {"lat": float(lat), "lng": float(lng), "radius_m": float(radius_meters)},
        ).first()
        if row:
            return db.get(MerchantMaster, row[0])
        return None

    candidates = db.scalars(
        select(MerchantMaster).where(
            MerchantMaster.lat.is_not(None),
            MerchantMaster.lng.is_not(None),
        )
    ).all()
    for candidate in candidates:
        if candidate.lat is None or candidate.lng is None:
            continue
        if haversine_meters(lat, lng, candidate.lat, candidate.lng) <= radius_meters:
            return candidate
    return None


def upsert_or_merge_merchant(
    db: Session,
    *,
    business_name: str,
    whatsapp_e164: str | None,
    ruc: str | None,
    zone_id: str | None,
    lat: float | None,
    lng: float | None,
    target_vertical: str,
    automation_score: int,
) -> tuple[MerchantMaster, str]:
    """Deduplicación multi-clave (whatsapp_e164 -> ruc -> nombre+zona -> geo <= 50m)."""
    norm_name = normalize_business_name(business_name)
    norm_wa = normalize_e164(whatsapp_e164)
    clean_ruc = re.sub(r"\D+", "", ruc or "") or None
    clean_zone = (zone_id or "").strip() or None

    matched: MerchantMaster | None = None

    if norm_wa:
        matched = db.scalar(
            select(MerchantMaster).where(MerchantMaster.whatsapp_e164 == norm_wa)
        )

    if matched is None and clean_ruc:
        matched = db.scalar(select(MerchantMaster).where(MerchantMaster.ruc == clean_ruc))

    if matched is None and norm_name and clean_zone:
        matched = db.scalar(
            select(MerchantMaster).where(
                MerchantMaster.normalized_name == norm_name,
                MerchantMaster.zone_id == clean_zone,
            )
        )

    if matched is None and lat is not None and lng is not None:
        matched = _find_nearby_merchant(db, lat=float(lat), lng=float(lng), radius_meters=50.0)

    wkt_geo = make_wkt_point(float(lat), float(lng)) if (lat is not None and lng is not None) else None

    if matched is not None:
        if business_name and not matched.business_name:
            matched.business_name = business_name
        if norm_name:
            matched.normalized_name = norm_name
        if norm_wa and not matched.whatsapp_e164:
            matched.whatsapp_e164 = norm_wa
        if clean_ruc and not matched.ruc:
            matched.ruc = clean_ruc
        if clean_zone and not matched.zone_id:
            matched.zone_id = clean_zone
        if lat is not None and lng is not None:
            matched.lat = float(lat)
            matched.lng = float(lng)
            matched.geo = wkt_geo
        if target_vertical and target_vertical != "PENDING_LABS":
            matched.target_vertical = target_vertical
        matched.automation_score = max(matched.automation_score, int(automation_score))
        matched.updated_at_utc = utc_now()
        db.add(matched)
        db.flush()
        return matched, "MERGED_EXISTING"

    created = MerchantMaster(
        business_name=business_name.strip(),
        normalized_name=norm_name or business_name.strip().lower(),
        whatsapp_e164=norm_wa,
        ruc=clean_ruc,
        zone_id=clean_zone,
        geo=wkt_geo,
        lat=float(lat) if lat is not None else None,
        lng=float(lng) if lng is not None else None,
        target_vertical=target_vertical,
        automation_score=int(automation_score),
    )
    db.add(created)
    db.flush()
    return created, "NEW_MERCHANT"
