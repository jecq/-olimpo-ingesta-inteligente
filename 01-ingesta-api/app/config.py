from functools import lru_cache
from pathlib import Path
from typing import List, Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Configuración centralizada del servicio 01-ingesta-api (Producción 24/7 + Pruebas)."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Olimpo Ingesta Inteligente API"
    app_version: str = "1.1.0"

    # Google Gemini API
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    allow_demo_fallback: bool = False

    # Base de datos (PostgreSQL/Supabase en producción; SQLite solo para pruebas locales)
    database_url: str = f"sqlite:///{(BASE_DIR / 'data' / 'olimpo_ingesta.db').as_posix()}"

    # CORS: en producción usa ALLOWED_ORIGINS (ej. https://tarjeta-viva.pages.dev,https://app.eolimpo.com)
    allowed_origins: str = ""
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    api_public_base_url: str = ""

    # Almacenamiento persistente de tarjetas y recortes SKU ("r2" | "supabase" | "local")
    storage_backend: Literal["local", "supabase", "r2"] = "local"

    # Supabase Storage (cuando STORAGE_BACKEND=supabase)
    supabase_url: str = ""
    supabase_service_role_key: str = ""
    supabase_storage_bucket: str = "olimpo-cards"
    supabase_public_base_url: str = ""

    # Cloudflare R2 S3-compatible (cuando STORAGE_BACKEND=r2)
    r2_account_id: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_bucket_name: str = "olimpo-cards"
    r2_public_base_url: str = ""
    r2_endpoint_url: str = ""

    # Taxonomía, tarifario y visión OpenCV / SuperRes
    taxonomy_path: str = str(BASE_DIR / "taxonomy.json")
    tarifario_path: str = str(BASE_DIR / "tarifario.json")
    static_dir: str = str(BASE_DIR / "static")
    models_dir: str = str(BASE_DIR / "models")
    enable_superres: bool = True
    superres_min_width: int = 1200
    target_min_width: int = 1400
    superres_model_url: str = (
        "https://github.com/Saafke/FSRCNN_Tensorflow/raw/master/models/FSRCNN_x2.pb"
    )
    max_upload_mb: int = 12

    @property
    def cors_origin_list(self) -> List[str]:
        raw = self.allowed_origins.strip() or self.cors_origins.strip()
        origins = [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]
        return origins or ["*"]

    @property
    def normalized_database_url(self) -> str:
        url = (self.database_url or "").strip()
        if url.startswith("postgres://"):
            return "postgresql+psycopg://" + url[len("postgres://") :]
        if url.startswith("postgresql://") and "+psycopg" not in url:
            return "postgresql+psycopg://" + url[len("postgresql://") :]
        return url

    @property
    def database_dialect(self) -> str:
        url = self.normalized_database_url
        if url.startswith("postgresql"):
            return "postgresql"
        if url.startswith("sqlite"):
            return "sqlite"
        return url.split(":", 1)[0]

    @property
    def static_path(self) -> Path:
        return Path(self.static_dir).resolve()

    @property
    def cards_dir(self) -> Path:
        path = self.static_path / "cards"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def crops_dir(self) -> Path:
        path = self.static_path / "crops"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def models_path(self) -> Path:
        path = Path(self.models_dir).resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
