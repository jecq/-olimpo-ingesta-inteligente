# OLIMPO-INGESTA-V2 · Plan de Implementación Fase 4A (Empaquetado Productivo 24/7)

- **Estado:** APROBADO (`Agente 01` redacta · `Agente 09` valida criterios verificables)
- **Rama:** `v2-ecosystem`
- **Aislamiento v1.0:** `01-ingesta-api/`, `02-tarjeta-viva-web/` y `03-app-campo-flutter/` permanecen 100% intactos (`git diff main -- 01-ingesta-api 02-tarjeta-viva-web 03-app-campo-flutter` vacío).

---

## 1. Lista Cerrada de Archivos y Propiedad de Agentes

### Agente 01 · Orquestador de Arquitectura
- `.agent/skills/cloud-deploy-24x7.md`
- `.agent/README.md` (sección Fase 4A con 12 skills activos)
- `docs/v2/FASE4A_DEPLOY_PLAN.md`
- `docs/v2/DECISIONS.md` (`ADR-012`)

### Agente 02 · Identidad, Seguridad y Datos
- `v2/auth/rbac.py`: vinculación automática del `google_sub` real en el primer login OAuth verificado (`email_verified == true`) cuando el registro fue pre-creado por `bootstrap_admin.py` con prefijo `pending-google-sub:<email>`.

### Agente 03 · Backend & Colas Asíncronas
- `v2/config.py`: default productivo de `allowed_origins` (`https://tarjeta.olimpoenterprise.space`), eliminación del fallback a `["*"]` en `cors_origin_list`, y agregado de `redis_tls_cert_reqs`.
- `v2/main.py`: validación fail-fast `validate_cors_origins(cfg)` rechazando `ALLOWED_ORIGINS=*`, lista vacía o URLs sin `https://` cuando `APP_ENV=production`.
- `v2/celery_app.py`: `build_redis_ssl_options` y `configure_redis_tls` para soportar `rediss://` además de `redis://`.

### Agente 09 · QA, Carga y DevOps
- `v2/.env.example`: sincronización de variables de arranque/producción (`ALLOWED_ORIGINS`, `RUN_MIGRATIONS_ON_START`, `WEB_CONCURRENCY`, `WORKER_MODE`, `CELERY_CONCURRENCY`, `REDIS_TLS_CERT_REQS`).
- `v2/api/Dockerfile` y `v2/worker/Dockerfile`: endurecimiento con usuario no-root (`USER appuser`), normalización LF y arranque mediante scripts en `v2/deploy/scripts/`.
- `v2/deploy/scripts/start_api.sh` (`${PORT:-8000}`, migración opcional `RUN_MIGRATIONS_ON_START=true`) y `v2/deploy/scripts/start_worker.sh` (`WORKER_MODE=worker|beat`, `--concurrency=${CELERY_CONCURRENCY:-2}`, `--max-tasks-per-child=50`, schedule en `/tmp/celerybeat-schedule`).
- `v2/deploy/supabase/00_enable_postgis.sql`
- `v2/deploy/r2/cors_private_bucket.json`
- `v2/deploy/railway/railway.api.json`, `railway.worker.json`, `railway.beat.json`
- `v2/deploy/DEPLOY_RUNBOOK.md`
- `v2/scripts/__init__.py`, `v2/scripts/bootstrap_admin.py`, `v2/scripts/smoke_prod.py`
- `.github/workflows/v2-ci.yml` (incorpora `pytest v2/tests/phase4_deploy -v`)
- `v2/tests/phase4_deploy/__init__.py`
- `v2/tests/phase4_deploy/test_cloud_deploy_packaging.py`

---

## 2. Impacto en Base de Datos y Contratos
- **Base de datos:** Sin cambios de esquema ni nueva migración Alembic (se mantiene en la revisión `0003_phase3_merchant_ownership`). `00_enable_postgis.sql` habilita la extensión `postgis` en Supabase antes de correr `alembic upgrade head`.
- **Contratos JSON (`schemas/v2/`):** Sin modificaciones (`2.0.0` y `1.0.0` intactos).

---

## 3. Criterios Numéricos de Aceptación
1. **CORS Fail-Fast en Producción:** `create_app(SettingsV2(app_env="production", allowed_origins="*"))`, vacío o `http://...` debe lanzar `ValueError` en `< 50 ms`; orígenes `https://...` explícitos pasan con `200/204` y header `Access-Control-Allow-Origin` exacto.
2. **Celery TLS:** URLs `rediss://...` generan `broker_use_ssl` y `redis_backend_use_ssl` con `ssl.CERT_REQUIRED` por defecto; URLs `redis://...` no fuerzan SSL.
3. **Idempotencia de `bootstrap_admin.py`:** Ejecutar `bootstrap_admin` 2 veces consecutivas sobre el mismo `--email` mantiene exactamente `1` registro `UserAuth` con `role == "SUPER_ADMIN"`, `status == "ACTIVE"` y los `10` verticales de `DEFAULT_VERTICALS` activos en `vertical_registry`.
4. **Smoke Probe (`smoke_prod.py`):** 7 verificaciones (`api_health`, `api_presign_unauthorized`, `api_cors_preflight`, `api_card_not_found`, `web_login_route`, `web_upload_route`, `web_cms_route`) retornando `0` cuando todas pasan y `1` si cualquiera falla.
5. **Compuerta completa:** `pytest v2/tests -v` 100% PASS, `ruff check v2/` 0 errores, `alembic upgrade head && alembic downgrade -1 && alembic upgrade head` PASS, `docker compose -f v2/docker-compose.yml config -q` PASS, `npx tsc --noEmit && npm run build` PASS en `v2/web/`.

---

## 4. Rollback y Aislamiento v1.0
- Todo cambio vive bajo `.agent/`, `docs/v2/`, `.github/workflows/v2-ci.yml` y `v2/` en la rama `v2-ecosystem`; revertible con `git revert` sobre el commit de Fase 4A sin impactar `main` ni los servicios v1.0.
