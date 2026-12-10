from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

V2_DIR = Path(__file__).resolve().parent


class SettingsV2(BaseSettings):
    """Configuración centralizada de OLIMPO-INGESTA-V2 (Phase 1)."""

    model_config = SettingsConfigDict(
        env_file=str(V2_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "production"
    app_name: str = "Olimpo Ingesta Inteligente v2 API"
    app_version: str = "2.0.0"

    # Google Gemini API (estándar contractual v2)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash-lite"
    allow_demo_fallback: bool = False

    # Base de datos (PostgreSQL + PostGIS en producción; SQLite solo para QA/local)
    database_url: str = "sqlite:///./v2_local.db"

    # Google OAuth 2.0 / JWKS Zero-Trust
    google_client_id: str = ""
    google_jwks_url: str = "https://www.googleapis.com/oauth2/v3/certs"
    jwks_cache_ttl_seconds: int = 3600

    # Cloudflare R2 Particionado (Privado vs. Público CDN)
    r2_account_id: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_endpoint_url: str = ""
    r2_bucket_private: str = "olimpo-private"
    r2_bucket_public: str = "olimpo-public"
    r2_public_domain: str = "media.olimpoenterprise.space"
    r2_presign_ttl_seconds: int = 300

    # Redis & Celery
    redis_url: str = "redis://redis:6379/0"
    redis_tls_cert_reqs: str = "CERT_REQUIRED"
    deferred_labs_min_seconds: int = 3600
    deferred_labs_max_seconds: int = 7200

    # Seguridad FinTech / Aprovisionamiento
    culqi_webhook_secret: str = ""
    olimpo_envelope_hmac_secret: str = ""

    # URL base pública de Tarjeta Viva v2 & CORS
    smart_card_public_base_url: str = "https://tarjeta.olimpoenterprise.space"
    allowed_origins: str = "https://tarjeta.olimpoenterprise.space"

    @property
    def cors_origin_list(self) -> list[str]:
        return [
            o.strip().rstrip("/")
            for o in (self.allowed_origins or "").split(",")
            if o.strip()
        ]

    @property
    def normalized_database_url(self) -> str:
        url = (self.database_url or "").strip()
        if url.startswith("postgres://"):
            return "postgresql+psycopg://" + url[len("postgres://") :]
        if url.startswith("postgresql://") and "+psycopg" not in url:
            return "postgresql+psycopg://" + url[len("postgresql://") :]
        return url


@lru_cache
def get_settings() -> SettingsV2:
    return SettingsV2()
