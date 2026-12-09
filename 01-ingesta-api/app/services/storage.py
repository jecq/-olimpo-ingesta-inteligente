from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

import boto3
import httpx

from app.config import Settings

logger = logging.getLogger(__name__)


class MediaStorageService:
    """Capa de almacenamiento persistente para tarjetas y recortes SKU.

    Soporta:
    - `r2`: Cloudflare R2 (S3-compatible) con URL pública HTTPS permanente.
    - `supabase`: Supabase Storage bucket público vía REST API.
    - `local`: Disco local `/static/cards/` y `/static/crops/` (respaldo solo para pruebas).
    """

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.backend = (settings.storage_backend or "local").lower().strip()
        self._r2_client = None

    def save_card(self, ingestion_id: str, jpeg_bytes: bytes) -> str:
        object_key = f"cards/{ingestion_id}.jpg"
        return self._put_object(
            object_key=object_key,
            data=jpeg_bytes,
            content_type="image/jpeg",
            local_path=self.settings.cards_dir / f"{ingestion_id}.jpg",
            local_url=f"/static/cards/{ingestion_id}.jpg",
        )

    def save_crop(self, filename: str, png_bytes: bytes) -> str:
        clean_name = Path(filename).with_suffix(".png").name
        object_key = f"crops/{clean_name}"
        return self._put_object(
            object_key=object_key,
            data=png_bytes,
            content_type="image/png",
            local_path=self.settings.crops_dir / clean_name,
            local_url=f"/static/crops/{clean_name}",
        )

    def _put_object(
        self,
        *,
        object_key: str,
        data: bytes,
        content_type: str,
        local_path: Path,
        local_url: str,
    ) -> str:
        if self.backend == "supabase":
            return self._upload_supabase(object_key, data, content_type)
        if self.backend == "r2":
            return self._upload_r2(object_key, data, content_type)

        # Fallback local (pruebas / desarrollo)
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_bytes(data)
        base = self.settings.api_public_base_url.strip().rstrip("/")
        if base and not base.startswith(("http://localhost", "http://127.0.0.1")):
            return f"{base}{local_url}"
        return local_url

    def _upload_supabase(self, object_key: str, data: bytes, content_type: str) -> str:
        supa_url = self.settings.supabase_url.strip().rstrip("/")
        supa_key = self.settings.supabase_service_role_key.strip()
        bucket = self.settings.supabase_storage_bucket.strip().strip("/")

        if not supa_url or not supa_key or not bucket:
            raise RuntimeError(
                "STORAGE_BACKEND=supabase requiere SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY y SUPABASE_STORAGE_BUCKET."
            )

        upload_url = f"{supa_url}/storage/v1/object/{bucket}/{object_key}"
        headers = {
            "Authorization": f"Bearer {supa_key}",
            "apikey": supa_key,
            "Content-Type": content_type,
            "x-upsert": "true",
            "Cache-Control": "31536000",
        }

        response = httpx.post(upload_url, content=data, headers=headers, timeout=25.0)
        if response.status_code not in (200, 201):
            raise RuntimeError(
                f"Error subiendo {object_key} a Supabase Storage ({response.status_code}): {response.text[:300]}"
            )

        public_base = self.settings.supabase_public_base_url.strip().rstrip("/")
        if public_base:
            return f"{public_base}/{object_key}"
        return f"{supa_url}/storage/v1/object/public/{bucket}/{object_key}"

    def _get_r2_client(self):
        if self._r2_client is not None:
            return self._r2_client

        endpoint = self.settings.r2_endpoint_url.strip().rstrip("/")
        if not endpoint and self.settings.r2_account_id.strip():
            endpoint = f"https://{self.settings.r2_account_id.strip()}.r2.cloudflarestorage.com"

        access_key = self.settings.r2_access_key_id.strip()
        secret_key = self.settings.r2_secret_access_key.strip()
        if not endpoint or not access_key or not secret_key:
            raise RuntimeError(
                "STORAGE_BACKEND=r2 requiere R2_ACCOUNT_ID (o R2_ENDPOINT_URL), R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, R2_BUCKET_NAME y R2_PUBLIC_BASE_URL."
            )

        self._r2_client = boto3.client(
            service_name="s3",
            endpoint_url=endpoint,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name="auto",
        )
        return self._r2_client

    def _upload_r2(self, object_key: str, data: bytes, content_type: str) -> str:
        bucket = self.settings.r2_bucket_name.strip()
        public_base = self.settings.r2_public_base_url.strip().rstrip("/")
        if not bucket or not public_base:
            raise RuntimeError(
                "STORAGE_BACKEND=r2 requiere R2_BUCKET_NAME y R2_PUBLIC_BASE_URL."
            )

        client = self._get_r2_client()
        client.put_object(
            Bucket=bucket,
            Key=object_key,
            Body=data,
            ContentType=content_type,
            CacheControl="public, max-age=31536000, immutable",
        )
        return f"{public_base}/{object_key}"
