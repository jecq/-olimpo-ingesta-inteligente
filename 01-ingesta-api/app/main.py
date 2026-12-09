from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import router as api_router
from app.config import get_settings
from app.db.database import init_db
from app.services.audit import DigitalAuditService
from app.services.taxonomy import TaxonomyService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("olimpo-ingesta-api")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    settings.cards_dir.mkdir(parents=True, exist_ok=True)
    settings.crops_dir.mkdir(parents=True, exist_ok=True)
    init_db()
    logger.info(
        "Olimpo Ingesta Inteligente API iniciada | modelo=%s | demo_fallback=%s",
        settings.gemini_model,
        settings.allow_demo_fallback,
    )
    yield


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Servicio de ingesta inteligente de tarjetas de negocio físicas con OpenCV, "
            "Google Gemini 2.5 Flash Structured Outputs, taxonomía eOlimpo Enterprise y auditoría digital."
        ),
        lifespan=lifespan,
    )

    origins = settings.cors_origin_list
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=(origins != ["*"]),
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Asegura carpetas estáticas antes de montar /static
    settings.cards_dir.mkdir(parents=True, exist_ok=True)
    settings.crops_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/static", StaticFiles(directory=str(settings.static_path)), name="static")

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception):
        logger.exception("Error no controlado en la API: %s", exc)
        return JSONResponse(
            status_code=500,
            content={"detail": "Error interno inesperado en el servicio de ingesta."},
        )

    @app.get("/", tags=["Health"])
    def root():
        return {
            "status": "ok",
            "service": "01-ingesta-api",
            "version": settings.app_version,
            "docs": "/docs",
            "health": "/health",
        }

    @app.get("/health", tags=["Health"])
    def healthcheck():
        taxonomy = TaxonomyService(settings.taxonomy_path)
        audit = DigitalAuditService(settings.tarifario_path)
        api_key = (settings.gemini_api_key or "").strip()
        gemini_configured = bool(
            api_key and api_key.lower() not in {"demo", "mock", "your_gemini_api_key_here", "changeme"}
        )
        return {
            "status": "ok",
            "service": "01-ingesta-api",
            "version": settings.app_version,
            "gemini_model": settings.gemini_model,
            "gemini_api_key_configured": gemini_configured,
            "allow_demo_fallback": settings.allow_demo_fallback,
            "database_dialect": settings.database_dialect,
            "storage_backend": settings.storage_backend,
            "allowed_origins": settings.cors_origin_list,
            "taxonomy_verticals": len(taxonomy.verticals),
            "tarifario_currency": audit.data.get("currency", "PEN"),
        }

    app.include_router(api_router)
    return app


app = create_app()
