from __future__ import annotations

import hashlib
import hmac
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import jsonschema

ENVELOPE_SCHEMA_PATH = (
    Path(__file__).resolve().parents[3]
    / "schemas"
    / "v2"
    / "OlimpoProvisionEnvelope.v2.schema.json"
)


@lru_cache(maxsize=2)
def _load_envelope_schema() -> dict[str, Any]:
    return json.loads(ENVELOPE_SCHEMA_PATH.read_text(encoding="utf-8"))


def compute_canonical_hmac(payload: dict[str, Any], secret: str) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    digest = hmac.new(
        secret.encode("utf-8"),
        canonical.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"sha256={digest}"


def verify_olimpo_signature(
    *,
    raw_body: bytes,
    parsed_payload: dict[str, Any],
    signature_header: str | None,
    secret: str,
) -> bool:
    """Verifica `X-Olimpo-Signature` en tiempo constante (`hmac.compare_digest`)."""
    if not secret or not signature_header:
        return False

    provided = signature_header.strip()
    if provided.lower().startswith("sha256="):
        provided_hex = provided[7:].strip().lower()
    else:
        provided_hex = provided.lower()

    expected_canonical = compute_canonical_hmac(parsed_payload, secret)[7:].lower()
    expected_raw = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest().lower()

    return hmac.compare_digest(expected_canonical, provided_hex) or hmac.compare_digest(
        expected_raw, provided_hex
    )


def validate_provision_envelope(payload: dict[str, Any]) -> dict[str, Any]:
    jsonschema.validate(instance=payload, schema=_load_envelope_schema())
    return payload
