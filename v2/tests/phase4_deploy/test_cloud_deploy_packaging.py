from __future__ import annotations

import json
import re
import ssl
import threading
from pathlib import Path

import httpx
import pytest
import redis
from celery import Celery
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from v2.auth.google_jwt import GoogleJWKSVerifier
from v2.auth.rbac import get_google_verifier
from v2.auth.roles import Role, UserStatus
from v2.celery_app import build_redis_ssl_options, celery_app, configure_redis_tls
from v2.config import SettingsV2
from v2.db.session import Base, create_db_engine, get_db, make_session_factory
from v2.deploy.hf.health_server import create_health_server
from v2.main import create_app
from v2.models.deduplication import DEFAULT_VERTICALS
from v2.models.entities import UserAuth, VerticalRegistry
from v2.scripts.bootstrap_admin import PENDING_SUB_PREFIX, bootstrap_admin
from v2.scripts.smoke_prod import main as smoke_main
from v2.scripts.smoke_prod import run_smoke_checks
from v2.tests.conftest import TEST_GOOGLE_CLIENT_ID

REPO_ROOT = Path(__file__).resolve().parents[3]
V2_ROOT = REPO_ROOT / "v2"
DEPLOY_ROOT = V2_ROOT / "deploy"


def test_cors_rejects_wildcard_and_insecure_origins_in_production() -> None:
    with pytest.raises(ValueError, match="ALLOWED_ORIGINS='\\*' está prohibido"):
        create_app(SettingsV2(app_env="production", allowed_origins="*"))

    with pytest.raises(ValueError, match="no puede estar vacío"):
        create_app(SettingsV2(app_env="production", allowed_origins="   "))

    with pytest.raises(ValueError, match="deben usar HTTPS"):
        create_app(
            SettingsV2(
                app_env="production",
                allowed_origins="http://tarjeta.olimpoenterprise.space",
            )
        )


def test_cors_allows_explicit_https_in_production_and_preflight_headers() -> None:
    app = create_app(
        SettingsV2(
            app_env="production",
            allowed_origins="https://tarjeta.olimpoenterprise.space/",
        )
    )
    with TestClient(app) as client:
        res = client.options(
            "/api/v2/intake/presign",
            headers={
                "Origin": "https://tarjeta.olimpoenterprise.space",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "authorization,content-type",
            },
        )
        assert res.status_code == 200
        assert (
            res.headers.get("access-control-allow-origin")
            == "https://tarjeta.olimpoenterprise.space"
        )

    dev_app = create_app(SettingsV2(app_env="development", allowed_origins="http://localhost:3000"))
    assert dev_app.title == "Olimpo Ingesta Inteligente v2 API"


def test_celery_tls_configuration_supports_rediss_and_plain_redis() -> None:
    assert redis.VERSION >= (6, 1, 0)
    assert build_redis_ssl_options("redis://redis:6379/0") is None

    req_opts = build_redis_ssl_options("rediss://default:pwd@redis.example.com:6379/0")
    assert req_opts == {"ssl_cert_reqs": ssl.CERT_REQUIRED}

    none_opts = build_redis_ssl_options(
        "rediss://default:pwd@redis.example.com:6379/0",
        cert_reqs_name="CERT_NONE",
    )
    assert none_opts == {"ssl_cert_reqs": ssl.CERT_NONE}

    with pytest.raises(ValueError, match="REDIS_TLS_CERT_REQS inválido"):
        build_redis_ssl_options("rediss://redis.example.com:6379/0", cert_reqs_name="INVALID")

    dummy_app = Celery("dummy_tls_test")
    applied = configure_redis_tls(
        dummy_app,
        "rediss://default:pwd@redis.example.com:6379/0",
        "CERT_REQUIRED",
    )
    assert applied == {"ssl_cert_reqs": ssl.CERT_REQUIRED}
    assert dummy_app.conf.broker_use_ssl == {"ssl_cert_reqs": ssl.CERT_REQUIRED}
    assert dummy_app.conf.redis_backend_use_ssl == {"ssl_cert_reqs": ssl.CERT_REQUIRED}


def test_deploy_manifests_cors_and_dockerfiles_are_valid() -> None:
    r2_cors = json.loads((DEPLOY_ROOT / "r2" / "cors_private_bucket.json").read_text(encoding="utf-8"))
    assert isinstance(r2_cors, list) and len(r2_cors) == 1
    rule = r2_cors[0]
    assert rule["AllowedOrigins"] == ["https://tarjeta.olimpoenterprise.space"]
    assert "*" not in rule["AllowedOrigins"]
    assert {"PUT", "GET", "HEAD"}.issubset(set(rule["AllowedMethods"]))
    assert "*" in rule["AllowedHeaders"]
    assert "ETag" in rule["ExposeHeaders"]

    for filename, expected_df, expected_health in (
        ("railway.api.json", "v2/api/Dockerfile", "/health"),
        ("railway.worker.json", "v2/worker/Dockerfile", None),
        ("railway.beat.json", "v2/worker/Dockerfile", None),
    ):
        manifest = json.loads((DEPLOY_ROOT / "railway" / filename).read_text(encoding="utf-8"))
        assert manifest["build"]["builder"] == "DOCKERFILE"
        assert manifest["build"]["dockerfilePath"] == expected_df
        assert "startCommand" in manifest["deploy"]
        if expected_health:
            assert manifest["deploy"]["healthcheckPath"] == expected_health

    api_df = (V2_ROOT / "api" / "Dockerfile").read_text(encoding="utf-8")
    worker_df = (V2_ROOT / "worker" / "Dockerfile").read_text(encoding="utf-8")
    assert "USER appuser" in api_df
    assert "USER appuser" in worker_df
    assert "/app/v2/deploy/scripts/start_api.sh" in api_df
    assert "/app/v2/deploy/scripts/start_worker.sh" in worker_df

    start_api = (DEPLOY_ROOT / "scripts" / "start_api.sh").read_text(encoding="utf-8")
    start_worker = (DEPLOY_ROOT / "scripts" / "start_worker.sh").read_text(encoding="utf-8")
    assert "${PORT:-8000}" in start_api
    assert "alembic upgrade head" in start_api
    assert "WORKER_MODE" in start_worker
    assert "q_intake_realtime,q_labs_deferred,q_dead_letter" in start_worker
    assert "--schedule=/tmp/celerybeat-schedule" in start_worker

    postgis_sql = (DEPLOY_ROOT / "supabase" / "00_enable_postgis.sql").read_text(encoding="utf-8")
    assert "CREATE EXTENSION IF NOT EXISTS postgis;" in postgis_sql


def test_bootstrap_admin_is_idempotent_and_links_real_google_sub_on_first_login(
    tmp_path: Path,
    rsa_keypair,
    make_google_jwt,
) -> None:
    _, jwks = rsa_keypair
    db_url = f"sqlite:///{(tmp_path / 'bootstrap_qa.db').as_posix()}"
    engine = create_db_engine(db_url)
    Base.metadata.create_all(bind=engine)
    session_factory = make_session_factory(engine)

    try:
        with session_factory() as db:
            first = bootstrap_admin(
                db,
                email="Owner.Admin@eOlimpo.pe",
                whatsapp="987654321",
            )
            assert first["action"] == "created"
            assert first["role"] == Role.SUPER_ADMIN.value
            assert first["status"] == UserStatus.ACTIVE.value
            assert first["google_sub_pending"] is True
            assert first["linked_whatsapp"] == "+51987654321"
            assert first["active_verticals_count"] == len(DEFAULT_VERTICALS)

            # Segunda ejecución con el mismo correo: idempotente (1 fila, sin duplicar)
            second = bootstrap_admin(db, email="owner.admin@eolimpo.pe")
            assert second["action"] == "updated"
            assert second["user_id"] == first["user_id"]
            assert second["google_sub"].startswith(PENDING_SUB_PREFIX)

            total_users = db.scalar(
                select(func.count(UserAuth.id)).where(
                    func.lower(UserAuth.email) == "owner.admin@eolimpo.pe"
                )
            )
            assert total_users == 1

            total_verticals = db.scalar(select(func.count(VerticalRegistry.vertical_code)))
            assert total_verticals == len(DEFAULT_VERTICALS)

        # Primer login real con Google OAuth vincula google_sub automáticamente
        settings = SettingsV2(
            app_env="production",
            database_url=db_url,
            google_client_id=TEST_GOOGLE_CLIENT_ID,
            allowed_origins="https://tarjeta.olimpoenterprise.space",
            allow_demo_fallback=False,
        )
        app = create_app(settings)
        verifier = GoogleJWKSVerifier(client_id=TEST_GOOGLE_CLIENT_ID, static_jwks=jwks)

        async def _override_db():
            s = session_factory()
            try:
                yield s
            finally:
                s.close()

        async def _override_verifier():
            return verifier

        app.dependency_overrides[get_db] = _override_db
        app.dependency_overrides[get_google_verifier] = _override_verifier

        token = make_google_jwt(
            sub="real-google-sub-owner-999",
            email="owner.admin@eolimpo.pe",
            email_verified=True,
        )
        with TestClient(app) as client:
            res = client.get("/api/v2/cms/cards", headers={"Authorization": f"Bearer {token}"})
            assert res.status_code == 200

        with session_factory() as db:
            persisted = db.scalar(
                select(UserAuth).where(UserAuth.email == "owner.admin@eolimpo.pe")
            )
            assert persisted is not None
            assert persisted.google_sub == "real-google-sub-owner-999"
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_smoke_prod_pass_and_failure_detection() -> None:
    api_url = "https://api-v2.olimpoenterprise.space"
    web_url = "https://tarjeta.olimpoenterprise.space"

    def _ok_handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET" and request.url.path == "/health":
            return httpx.Response(200, json={"status": "ok"})
        if request.method == "POST" and request.url.path == "/api/v2/intake/presign":
            return httpx.Response(401, json={"detail": "Autenticación requerida"})
        if request.method == "OPTIONS" and request.url.path == "/api/v2/intake/presign":
            return httpx.Response(
                200,
                headers={"Access-Control-Allow-Origin": web_url},
            )
        if request.method == "GET" and request.url.path == "/api/v2/cards/__smoke-nonexistent__":
            return httpx.Response(404, json={"detail": "No encontrado"})
        if (
            request.method == "GET"
            and str(request.url).startswith(web_url)
            and request.url.path in ("/login/", "/upload/", "/cms/")
        ):
            return httpx.Response(200, text="<html>ok</html>")
        return httpx.Response(500)

    with httpx.Client(transport=httpx.MockTransport(_ok_handler)) as mock_client:
        results = run_smoke_checks(api_url, web_url, client=mock_client)
        assert len(results) == 7
        assert all(r.ok for r in results), results

    def _broken_handler(request: httpx.Request) -> httpx.Response:
        if request.method == "OPTIONS":
            # Wildcard inválido para producción
            return httpx.Response(200, headers={"Access-Control-Allow-Origin": "*"})
        if request.url.path == "/upload/":
            return httpx.Response(404, text="not found")
        return _ok_handler(request)

    with httpx.Client(transport=httpx.MockTransport(_broken_handler)) as broken_client:
        broken_results = run_smoke_checks(api_url, web_url, client=broken_client)
        failed = {r.name for r in broken_results if not r.ok}
        assert failed == {"api_cors_preflight", "web_upload_route"}

    # Verifica también validación de argumentos inválidos por CLI sin salida exit 0
    assert smoke_main(["--api-url", "", "--web-url", web_url]) == 1


def test_upstash_quota_tuning_hf_space_and_render_v2_manifest() -> None:
    assert celery_app.conf.worker_enable_remote_control is False
    assert celery_app.conf.broker_transport_options["visibility_timeout"] == 10800

    start_worker = (DEPLOY_ROOT / "scripts" / "start_worker.sh").read_text(encoding="utf-8")
    for flag in ("--without-gossip", "--without-mingle", "--without-heartbeat"):
        assert flag in start_worker

    hf_root = DEPLOY_ROOT / "hf"
    hf_dockerfile = (hf_root / "Dockerfile").read_text(encoding="utf-8")
    hf_start = (hf_root / "start_hf_worker.sh").read_text(encoding="utf-8")
    hf_readme = (hf_root / "README.md").read_text(encoding="utf-8")
    assert "USER appuser" in hf_dockerfile
    assert "MALLOC_ARENA_MAX=2" in hf_dockerfile
    assert "ca-certificates" in hf_dockerfile
    assert "EXPOSE 7860" in hf_dockerfile
    assert "/app/v2/deploy/hf/start_hf_worker.sh" in hf_dockerfile
    assert "v2.deploy.hf.health_server" in hf_start
    assert "CELERY_POOL:-solo" in hf_start
    assert "--pool=solo" in hf_start
    assert "--schedule=/tmp/celerybeat-schedule" in hf_start
    for flag in ("--without-gossip", "--without-mingle", "--without-heartbeat"):
        assert flag in hf_start
    assert "app_port: 7860" in hf_readme
    assert "sdk: docker" in hf_readme

    render_manifest = (DEPLOY_ROOT / "render" / "render.v2.yaml").read_text(encoding="utf-8")
    assert "name: olimpo-ingesta-v2-api" in render_manifest
    assert "plan: free" in render_manifest
    assert "branch: v2-ecosystem" in render_manifest
    assert "dockerfilePath: v2/api/Dockerfile" in render_manifest
    assert "healthCheckPath: /health" in render_manifest
    assert "value: https://tarjeta.olimpoenterprise.space" in render_manifest
    assert 'value: "*"' not in render_manifest
    assert "RUN_MIGRATIONS_ON_START" in render_manifest

    # Verifica que el servidor HTTP mínimo de HF Space responde 200 OK en /health y /
    server = create_health_server(host="127.0.0.1", port=0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        res_health = httpx.get(f"http://127.0.0.1:{port}/health", timeout=5.0)
        assert res_health.status_code == 200
        payload = res_health.json()
        assert payload["status"] == "ok"
        assert payload["service"] == "olimpo-ingesta-v2-hf-worker"
        assert "q_intake_realtime" in payload["queues"]

        res_root = httpx.get(f"http://127.0.0.1:{port}/", timeout=5.0)
        assert res_root.status_code == 200

        res_404 = httpx.get(f"http://127.0.0.1:{port}/unknown", timeout=5.0)
        assert res_404.status_code == 404
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)


def test_alembic_revision_ids_fit_postgres_varchar32() -> None:
    versions_dir = V2_ROOT / "migrations" / "versions"
    migration_files = sorted(versions_dir.glob("*.py"))
    assert len(migration_files) >= 3
    pattern = re.compile(r'^revision(?:\s*:\s*str)?\s*=\s*["\']([^"\']+)["\']', re.MULTILINE)
    for file_path in migration_files:
        text = file_path.read_text(encoding="utf-8")
        match = pattern.search(text)
        assert match is not None, f"Falta revision en {file_path.name}"
        rev_id = match.group(1)
        assert len(rev_id) <= 32, (
            f"Revision ID {rev_id!r} ({len(rev_id)} chars) excede VARCHAR(32) en PostgreSQL"
        )
