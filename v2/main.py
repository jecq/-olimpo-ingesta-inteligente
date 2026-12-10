from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from v2.api.routes import cards_router, cms_router, intake_router, payments_router
from v2.config import SettingsV2, get_settings


def validate_cors_origins(cfg: SettingsV2) -> list[str]:
    """Valida orígenes CORS y prohíbe comodines o HTTP inseguro en producción."""
    origins = cfg.cors_origin_list
    env = (cfg.app_env or "").strip().lower()
    if env == "production":
        if not origins:
            raise ValueError(
                "ALLOWED_ORIGINS no puede estar vacío cuando APP_ENV=production."
            )
        for origin in origins:
            if "*" in origin:
                raise ValueError(
                    "ALLOWED_ORIGINS='*' está prohibido en APP_ENV=production; "
                    "declara orígenes HTTPS explícitos."
                )
            if not origin.startswith("https://"):
                raise ValueError(
                    "En APP_ENV=production todos los orígenes de ALLOWED_ORIGINS "
                    f"deben usar HTTPS: {origin}"
                )
        return origins
    return origins or ["http://localhost:3000"]


def create_app(settings: SettingsV2 | None = None) -> FastAPI:
    cfg = settings or get_settings()
    cors_origins = validate_cors_origins(cfg)
    app = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        description="API Gateway asíncrono Zero-Trust de OLIMPO-INGESTA-V2.",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health", tags=["Health"])
    def health() -> dict[str, object]:
        return {
            "status": "ok",
            "service": "olimpo-ingesta-v2-api",
            "version": cfg.app_version,
            "gemini_model": cfg.gemini_model,
            "allow_demo_fallback": cfg.allow_demo_fallback,
        }

    app.include_router(intake_router)
    app.include_router(payments_router)
    app.include_router(cards_router)
    app.include_router(cms_router)
    return app


app = create_app()
