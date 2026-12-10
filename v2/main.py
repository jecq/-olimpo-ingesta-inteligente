from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from v2.api.routes import cards_router, cms_router, intake_router, payments_router
from v2.config import SettingsV2, get_settings


def create_app(settings: SettingsV2 | None = None) -> FastAPI:
    cfg = settings or get_settings()
    app = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        description="API Gateway asíncrono Zero-Trust de OLIMPO-INGESTA-V2.",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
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
