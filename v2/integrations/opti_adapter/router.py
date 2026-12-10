from __future__ import annotations

import json
from collections.abc import Callable
from typing import Annotated, Any

import jsonschema
from fastapi import APIRouter, Header, HTTPException, Request, status

from v2.integrations.opti_adapter.verifier import (
    validate_provision_envelope,
    verify_olimpo_signature,
)


def create_opti_receiver_router(
    *,
    hmac_secret: str,
    on_provision: Callable[[dict[str, Any]], str],
    idempotency_store: dict[str, str] | None = None,
    prefix: str = "/webhooks/olimpo",
) -> APIRouter:
    """Router FastAPI reusable para cualquier SaaS `Opti[NN]` receptor de OlimpoProvisionEnvelope."""
    router = APIRouter(prefix=prefix, tags=["Opti Provision Adapter v2"])
    processed_keys = idempotency_store if idempotency_store is not None else {}

    @router.post("/provision", status_code=status.HTTP_200_OK)
    async def receive_olimpo_provision(
        request: Request,
        x_olimpo_signature: Annotated[str | None, Header(alias="X-Olimpo-Signature")] = None,
        x_idempotency_key: Annotated[str | None, Header(alias="X-Idempotency-Key")] = None,
    ) -> dict[str, Any]:
        raw_body = await request.body()
        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Payload JSON inválido.",
            ) from exc

        if not isinstance(payload, dict):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="El cuerpo debe ser un objeto JSON.",
            )

        if not verify_olimpo_signature(
            raw_body=raw_body,
            parsed_payload=payload,
            signature_header=x_olimpo_signature,
            secret=hmac_secret,
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Firma HMAC X-Olimpo-Signature inválida o ausente.",
            )

        idem = (x_idempotency_key or payload.get("idempotency_key") or "").strip()
        if len(idem) < 8:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Header X-Idempotency-Key obligatorio (mínimo 8 caracteres).",
            )

        try:
            validate_provision_envelope(payload)
        except jsonschema.ValidationError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"OlimpoProvisionEnvelope inválido: {exc.message}",
            ) from exc

        if idem in processed_keys:
            return {
                "status": "accepted",
                "idempotent_replay": True,
                "external_tenant_id": processed_keys[idem],
                "event_id": payload["event_id"],
                "target_vertical": payload["triage"]["target_vertical"],
            }

        external_tenant_id = on_provision(payload)
        processed_keys[idem] = external_tenant_id
        return {
            "status": "accepted",
            "idempotent_replay": False,
            "external_tenant_id": external_tenant_id,
            "event_id": payload["event_id"],
            "target_vertical": payload["triage"]["target_vertical"],
        }

    return router
