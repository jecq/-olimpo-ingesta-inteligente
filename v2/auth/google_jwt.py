from __future__ import annotations

import logging
import threading
import time
from typing import Any

import httpx
import jwt
from fastapi import HTTPException, status
from jwt.algorithms import RSAAlgorithm

logger = logging.getLogger(__name__)

GOOGLE_ISSUERS = ("https://accounts.google.com", "accounts.google.com")


class GoogleJWKSVerifier:
    """Verificador estricto de Google OAuth 2.0 ID Tokens (RS256 + JWKS cacheado 1h)."""

    def __init__(
        self,
        *,
        client_id: str,
        jwks_url: str = "https://www.googleapis.com/oauth2/v3/certs",
        cache_ttl_seconds: int = 3600,
        static_jwks: dict[str, Any] | None = None,
    ) -> None:
        self.client_id = client_id
        self.jwks_url = jwks_url
        self.cache_ttl_seconds = cache_ttl_seconds
        self._lock = threading.Lock()
        self._cached_jwks: dict[str, Any] | None = static_jwks
        self._parsed_keys: dict[str, Any] = {}
        self._cache_expires_at: float = float("inf") if static_jwks is not None else 0.0

    def _get_jwks(self, force_refresh: bool = False) -> dict[str, Any]:
        now = time.monotonic()
        with self._lock:
            if not force_refresh and self._cached_jwks is not None and now < self._cache_expires_at:
                return self._cached_jwks

            try:
                resp = httpx.get(self.jwks_url, timeout=5.0)
                resp.raise_for_status()
                jwks_data = resp.json()
                if not isinstance(jwks_data, dict) or "keys" not in jwks_data:
                    raise ValueError("Formato JWKS inválido")
                self._cached_jwks = jwks_data
                self._parsed_keys.clear()
                self._cache_expires_at = now + self.cache_ttl_seconds
                return jwks_data
            except Exception as exc:
                logger.warning("Error consultando Google JWKS (%s): %s", self.jwks_url, exc)
                if self._cached_jwks is not None:
                    return self._cached_jwks
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="No se pudo validar las llaves públicas de Google.",
                ) from exc

    def _resolve_public_key(self, token: str) -> Any:
        try:
            header = jwt.get_unverified_header(token)
        except jwt.InvalidTokenError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token Bearer malformado.",
            ) from exc

        kid = header.get("kid")
        if not kid:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token sin identificador de llave (kid).",
            )

        for force_refresh in (False, True):
            if not force_refresh and kid in self._parsed_keys:
                return self._parsed_keys[kid]
            jwks = self._get_jwks(force_refresh=force_refresh)
            for jwk_entry in jwks.get("keys", []):
                if jwk_entry.get("kid") == kid:
                    parsed = RSAAlgorithm.from_jwk(jwk_entry)
                    self._parsed_keys[kid] = parsed
                    return parsed
            if self._cache_expires_at == float("inf"):
                break

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Llave pública Google (kid) no reconocida.",
        )

    def verify_id_token(self, token: str) -> dict[str, Any]:
        if not self.client_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="GOOGLE_CLIENT_ID no configurado en el servidor.",
            )

        public_key = self._resolve_public_key(token)
        try:
            claims = jwt.decode(
                token,
                key=public_key,
                algorithms=["RS256"],
                audience=self.client_id,
                issuer=list(GOOGLE_ISSUERS),
                options={
                    "require": ["sub", "email", "exp", "aud", "iss"],
                    "verify_signature": True,
                    "verify_exp": True,
                    "verify_aud": True,
                    "verify_iss": True,
                },
            )
        except jwt.ExpiredSignatureError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token Google expirado.",
            ) from exc
        except jwt.InvalidTokenError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token Google inválido.",
            ) from exc

        if claims.get("email_verified") is not True:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="La cuenta de Google no tiene el correo verificado (email_verified=true requerido).",
            )

        return claims
