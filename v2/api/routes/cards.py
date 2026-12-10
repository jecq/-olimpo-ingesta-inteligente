from __future__ import annotations

import copy
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from v2.db.session import get_db
from v2.models.entities import SmartCard

router = APIRouter(prefix="/api/v2/cards", tags=["Smart Cards Public Read v2"])


@router.get("/{slug}", status_code=status.HTTP_200_OK)
async def get_public_smart_card(
    slug: str,
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    """Lectura pública controlada exclusiva para tarjetas `visibility == PUBLIC_PUBLISHED`."""
    card = db.scalar(
        select(SmartCard).where(
            SmartCard.slug == slug.strip(),
            SmartCard.visibility == "PUBLIC_PUBLISHED",
        )
    )
    if card is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tarjeta inteligente no encontrada o no publicada.",
        )

    payload = copy.deepcopy(card.contract_payload_json)
    media = payload.get("media")
    if isinstance(media, dict):
        media.pop("raw_source_ref", None)
    return payload
