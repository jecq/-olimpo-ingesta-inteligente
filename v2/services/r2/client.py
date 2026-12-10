from __future__ import annotations

import threading
from typing import Protocol

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

PRIVATE_PREFIXES = ("raw/", "quarantine/", "vouchers/")
PUBLIC_PREFIXES = ("cards/", "crops/", "public-assets/")
MAX_PRESIGN_TTL_SECONDS = 300


def _assert_private_key(object_key: str) -> None:
    if not any(object_key.startswith(prefix) for prefix in PRIVATE_PREFIXES):
        raise ValueError(
            f"Clave '{object_key}' rechazada: los objetos privados deben vivir en {PRIVATE_PREFIXES}."
        )


def _assert_public_key(object_key: str) -> None:
    if not any(object_key.startswith(prefix) for prefix in PUBLIC_PREFIXES):
        raise ValueError(
            f"Clave '{object_key}' rechazada: los objetos públicos solo pueden escribirse en {PUBLIC_PREFIXES}."
        )


def _assert_valid_ttl(ttl_seconds: int) -> int:
    ttl = int(ttl_seconds)
    if ttl < 1 or ttl > MAX_PRESIGN_TTL_SECONDS:
        raise ValueError(
            f"TTL inválido ({ttl}s): las URLs firmadas privadas deben tener TTL entre 1 y {MAX_PRESIGN_TTL_SECONDS}s."
        )
    return ttl


class R2ServiceProtocol(Protocol):
    def generate_presigned_put(
        self, object_key: str, content_type: str, ttl_seconds: int = MAX_PRESIGN_TTL_SECONDS
    ) -> str: ...

    def generate_presigned_get(
        self, object_key: str, ttl_seconds: int = MAX_PRESIGN_TTL_SECONDS
    ) -> str: ...

    def object_exists(self, object_key: str) -> bool: ...

    def get_private_bytes(self, object_key: str) -> bytes: ...

    def put_private_bytes(self, object_key: str, data: bytes, content_type: str) -> str: ...

    def put_public_bytes(self, object_key: str, data: bytes, content_type: str) -> str: ...


class CloudflareR2Service:
    """Gestor estricto Cloudflare R2 con buckets separados: privado (sin acceso anónimo) vs. público CDN."""

    def __init__(
        self,
        *,
        account_id: str,
        access_key_id: str,
        secret_access_key: str,
        bucket_private: str,
        bucket_public: str,
        public_domain: str = "media.olimpoenterprise.space",
        endpoint_url: str = "",
    ) -> None:
        self.bucket_private = bucket_private
        self.bucket_public = bucket_public
        self.public_domain = public_domain.strip().rstrip("/")
        resolved_endpoint = endpoint_url.strip() or (
            f"https://{account_id}.r2.cloudflarestorage.com"
        )
        self._client = boto3.client(
            "s3",
            endpoint_url=resolved_endpoint,
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
            region_name="auto",
            config=Config(signature_version="s3v4"),
        )

    def generate_presigned_put(
        self,
        object_key: str,
        content_type: str,
        ttl_seconds: int = MAX_PRESIGN_TTL_SECONDS,
    ) -> str:
        _assert_private_key(object_key)
        ttl = _assert_valid_ttl(ttl_seconds)
        return self._client.generate_presigned_url(
            "put_object",
            Params={
                "Bucket": self.bucket_private,
                "Key": object_key,
                "ContentType": content_type,
            },
            ExpiresIn=ttl,
        )

    def generate_presigned_get(
        self,
        object_key: str,
        ttl_seconds: int = MAX_PRESIGN_TTL_SECONDS,
    ) -> str:
        _assert_private_key(object_key)
        ttl = _assert_valid_ttl(ttl_seconds)
        return self._client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket_private, "Key": object_key},
            ExpiresIn=ttl,
        )

    def object_exists(self, object_key: str) -> bool:
        _assert_private_key(object_key)
        try:
            self._client.head_object(Bucket=self.bucket_private, Key=object_key)
            return True
        except ClientError:
            return False

    def get_private_bytes(self, object_key: str) -> bytes:
        _assert_private_key(object_key)
        obj = self._client.get_object(Bucket=self.bucket_private, Key=object_key)
        return obj["Body"].read()

    def put_private_bytes(self, object_key: str, data: bytes, content_type: str) -> str:
        _assert_private_key(object_key)
        self._client.put_object(
            Bucket=self.bucket_private,
            Key=object_key,
            Body=data,
            ContentType=content_type,
        )
        return object_key

    def put_public_bytes(self, object_key: str, data: bytes, content_type: str) -> str:
        _assert_public_key(object_key)
        self._client.put_object(
            Bucket=self.bucket_public,
            Key=object_key,
            Body=data,
            ContentType=content_type,
            CacheControl="public, max-age=31536000, immutable",
        )
        return f"https://{self.public_domain}/{object_key}"


class InMemoryR2Service:
    """Almacenamiento R2 en memoria para pruebas con las mismas reglas de partición y TTL."""

    def __init__(
        self,
        *,
        bucket_private: str = "olimpo-private",
        bucket_public: str = "olimpo-public",
        public_domain: str = "media.olimpoenterprise.space",
    ) -> None:
        self.bucket_private = bucket_private
        self.bucket_public = bucket_public
        self.public_domain = public_domain.strip().rstrip("/")
        self._lock = threading.Lock()
        self.private_objects: dict[str, tuple[bytes, str]] = {}
        self.public_objects: dict[str, tuple[bytes, str]] = {}

    def generate_presigned_put(
        self,
        object_key: str,
        content_type: str,
        ttl_seconds: int = MAX_PRESIGN_TTL_SECONDS,
    ) -> str:
        _assert_private_key(object_key)
        ttl = _assert_valid_ttl(ttl_seconds)
        return (
            f"https://{self.bucket_private}.r2.internal/{object_key}"
            f"?X-Amz-Expires={ttl}&Content-Type={content_type}"
        )

    def generate_presigned_get(
        self,
        object_key: str,
        ttl_seconds: int = MAX_PRESIGN_TTL_SECONDS,
    ) -> str:
        _assert_private_key(object_key)
        ttl = _assert_valid_ttl(ttl_seconds)
        return f"https://{self.bucket_private}.r2.internal/{object_key}?X-Amz-Expires={ttl}"

    def object_exists(self, object_key: str) -> bool:
        _assert_private_key(object_key)
        with self._lock:
            return object_key in self.private_objects

    def get_private_bytes(self, object_key: str) -> bytes:
        _assert_private_key(object_key)
        with self._lock:
            if object_key not in self.private_objects:
                raise FileNotFoundError(f"Objeto privado no encontrado: {object_key}")
            return self.private_objects[object_key][0]

    def put_private_bytes(self, object_key: str, data: bytes, content_type: str) -> str:
        _assert_private_key(object_key)
        with self._lock:
            self.private_objects[object_key] = (data, content_type)
        return object_key

    def put_public_bytes(self, object_key: str, data: bytes, content_type: str) -> str:
        _assert_public_key(object_key)
        with self._lock:
            self.public_objects[object_key] = (data, content_type)
        return f"https://{self.public_domain}/{object_key}"
