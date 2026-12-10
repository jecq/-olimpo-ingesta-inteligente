from __future__ import annotations

import io
import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import jsonschema
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from jwt.algorithms import RSAAlgorithm
from PIL import Image, ImageDraw

from v2.api.deps import get_intake_dispatcher, get_r2_service
from v2.auth.google_jwt import GoogleJWKSVerifier
from v2.auth.rbac import get_google_verifier
from v2.auth.roles import Role, UserStatus
from v2.config import SettingsV2, get_settings
from v2.db.session import Base, create_db_engine, get_db, make_session_factory
from v2.main import create_app
from v2.models.deduplication import seed_default_verticals
from v2.models.entities import UserAuth
from v2.services.r2.client import InMemoryR2Service

REPO_ROOT = Path(__file__).resolve().parents[2]
SCHEMAS_DIR = REPO_ROOT / "schemas" / "v2"

TEST_GOOGLE_CLIENT_ID = "olimpo-v2-test-client.apps.googleusercontent.com"
TEST_CULQI_SECRET = "culqi_hmac_test_secret_v2"
TEST_ENVELOPE_SECRET = "olimpo_envelope_hmac_test_secret_v2"


@pytest.fixture(scope="session")
def rsa_keypair():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_jwk = json.loads(RSAAlgorithm.to_jwk(private_key.public_key()))
    public_jwk["kid"] = "olimpo-test-kid-1"
    public_jwk["use"] = "sig"
    public_jwk["alg"] = "RS256"
    jwks = {"keys": [public_jwk]}
    return private_key, jwks


@pytest.fixture(scope="session")
def make_google_jwt(rsa_keypair) -> Callable[..., str]:
    private_key, _ = rsa_keypair

    def _factory(
        *,
        sub: str,
        email: str,
        email_verified: bool = True,
        aud: str = TEST_GOOGLE_CLIENT_ID,
        iss: str = "https://accounts.google.com",
        exp_delta_seconds: int = 3600,
        kid: str = "olimpo-test-kid-1",
        signing_key: Any = None,
    ) -> str:
        now = datetime.now(UTC)
        payload = {
            "sub": sub,
            "email": email,
            "email_verified": email_verified,
            "aud": aud,
            "iss": iss,
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(seconds=exp_delta_seconds)).timestamp()),
        }
        return jwt.encode(
            payload,
            signing_key or private_key,
            algorithm="RS256",
            headers={"kid": kid},
        )

    return _factory


def load_schema(filename: str) -> dict[str, Any]:
    return json.loads((SCHEMAS_DIR / filename).read_text(encoding="utf-8"))


def validate_against_schema(payload: dict[str, Any], schema_filename: str) -> None:
    schema = load_schema(schema_filename)
    jsonschema.validate(instance=payload, schema=schema)


def make_test_image_jpeg(
    width: int = 960,
    height: int = 600,
    color: tuple[int, int, int] = (240, 245, 250),
) -> bytes:
    """Genera tarjeta sintética nítida con bloque visual colorido para superar el filtro Laplaciano."""
    img = Image.new("RGB", (width, height), color)
    draw = ImageDraw.Draw(img)
    # Cabecera de marca y franjas de texto nítidas (proporcional al lienzo)
    margin_x = max(12, round(width * 0.04))
    margin_y = max(12, round(height * 0.06))
    draw.rectangle(
        (margin_x, margin_y, width - margin_x, height - margin_y),
        outline=(15, 23, 42),
        width=6,
    )
    draw.rectangle(
        (round(width * 0.07), round(height * 0.09), round(width * 0.62), round(height * 0.18)),
        fill=(37, 99, 235),
    )
    # Bloque visual de producto colorido dentro de [200, 120, 620, 480] (escala 0..1000)
    px1 = round(width * 0.13)
    py1 = round(height * 0.21)
    px2 = round(width * 0.47)
    py2 = round(height * 0.61)
    draw.rectangle((px1, py1, px2, py2), fill=(234, 88, 12), outline=(124, 45, 18), width=4)
    draw.ellipse(
        (px1 + 16, py1 + 16, max(px1 + 24, px2 - 16), max(py1 + 24, py2 - 16)),
        fill=(16, 185, 129),
    )
    # Líneas tipo datos de contacto a la derecha
    rx1 = round(width * 0.54)
    rx2 = round(width * 0.88)
    for row_idx in range(4):
        ry = round(height * (0.28 + row_idx * 0.11))
        draw.rectangle((rx1, ry, rx2, ry + max(6, round(height * 0.025))), fill=(30, 41, 59))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


@pytest.fixture()
def v2_env(tmp_path: Path, rsa_keypair, monkeypatch):
    _, jwks = rsa_keypair
    db_file = tmp_path / "olimpo_v2_qa.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("GOOGLE_CLIENT_ID", TEST_GOOGLE_CLIENT_ID)
    monkeypatch.setenv("CULQI_WEBHOOK_SECRET", TEST_CULQI_SECRET)
    monkeypatch.setenv("OLIMPO_ENVELOPE_HMAC_SECRET", TEST_ENVELOPE_SECRET)
    monkeypatch.setenv("GEMINI_MODEL", "gemini-2.5-flash-lite")
    monkeypatch.setenv("ALLOW_DEMO_FALLBACK", "false")
    get_settings.cache_clear()

    settings = SettingsV2(
        database_url=db_url,
        google_client_id=TEST_GOOGLE_CLIENT_ID,
        culqi_webhook_secret=TEST_CULQI_SECRET,
        olimpo_envelope_hmac_secret=TEST_ENVELOPE_SECRET,
        gemini_model="gemini-2.5-flash-lite",
        allow_demo_fallback=False,
    )

    engine = create_db_engine(db_url)
    Base.metadata.create_all(bind=engine)
    session_factory = make_session_factory(engine)

    with session_factory() as seed_db:
        seed_default_verticals(seed_db)

        users = {
            "seller": UserAuth(
                id="usr-seller-01",
                google_sub="sub-seller-01",
                email="seller1@eolimpo.pe",
                role=Role.VENDEDOR_CAMPO.value,
                status=UserStatus.ACTIVE.value,
                zone_id="LIM-SURCO",
                linked_whatsapp="+51911222333",
            ),
            "seller_other": UserAuth(
                id="usr-seller-02",
                google_sub="sub-seller-02",
                email="seller2@eolimpo.pe",
                role=Role.VENDEDOR_CAMPO.value,
                status=UserStatus.ACTIVE.value,
                zone_id="LIM-NORTE",
                linked_whatsapp="+51911222444",
            ),
            "supervisor": UserAuth(
                id="usr-sup-01",
                google_sub="sub-sup-01",
                email="sup.surco@eolimpo.pe",
                role=Role.SUPERVISOR_ZONA.value,
                status=UserStatus.ACTIVE.value,
                zone_id="LIM-SURCO",
                linked_whatsapp="+51911222555",
            ),
            "merchant_owner": UserAuth(
                id="usr-merch-01",
                google_sub="sub-merch-01",
                email="titular@abarrotes.pe",
                role=Role.COMERCIANTE_TITULAR.value,
                status=UserStatus.ACTIVE.value,
                zone_id="LIM-SURCO",
                merchant_id="merch-alpha-01",
            ),
            "merchant_other": UserAuth(
                id="usr-merch-02",
                google_sub="sub-merch-02",
                email="otro.titular@gastro.pe",
                role=Role.COMERCIANTE_TITULAR.value,
                status=UserStatus.ACTIVE.value,
                zone_id="LIM-SURCO",
                merchant_id="merch-beta-02",
            ),
            "remote_wa": UserAuth(
                id="usr-n8n-01",
                google_sub="sub-n8n-01",
                email="wa-bridge@eolimpo.pe",
                role=Role.CANAL_REMOTO_VERIFICADO.value,
                status=UserStatus.ACTIVE.value,
                zone_id="LIM-SURCO",
            ),
            "admin": UserAuth(
                id="usr-admin-01",
                google_sub="sub-admin-01",
                email="admin@eolimpo.pe",
                role=Role.SUPER_ADMIN.value,
                status=UserStatus.ACTIVE.value,
            ),
            "suspended": UserAuth(
                id="usr-susp-01",
                google_sub="sub-susp-01",
                email="suspended@eolimpo.pe",
                role=Role.VENDEDOR_CAMPO.value,
                status=UserStatus.SUSPENDED.value,
                zone_id="LIM-SURCO",
                linked_whatsapp="+51911222999",
            ),
        }
        seed_db.add_all(users.values())
        seed_db.commit()

    r2 = InMemoryR2Service()
    dispatched_jobs: list[str] = []
    verifier = GoogleJWKSVerifier(client_id=TEST_GOOGLE_CLIENT_ID, static_jwks=jwks)

    app = create_app(settings)

    async def _override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    async def _override_verifier():
        return verifier

    async def _override_r2():
        return r2

    async def _override_dispatcher():
        return lambda job_id: dispatched_jobs.append(job_id)

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_google_verifier] = _override_verifier
    app.dependency_overrides[get_r2_service] = _override_r2
    app.dependency_overrides[get_intake_dispatcher] = _override_dispatcher

    with TestClient(app) as client:
        yield {
            "client": client,
            "app": app,
            "db_factory": session_factory,
            "r2": r2,
            "dispatched_jobs": dispatched_jobs,
            "settings": settings,
            "engine": engine,
            "users": users,
        }

    Base.metadata.drop_all(bind=engine)
    engine.dispose()
    get_settings.cache_clear()
