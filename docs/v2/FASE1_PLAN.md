# OLIMPO-INGESTA-V2 · Plan de Implementación Fase 1

- **Estado:** APROBADO (`Agente 01` redacta · `Agente 09` valida criterios verificables)
- **Rama:** `v2-ecosystem`
- **Aislamiento v1.0:** `01-ingesta-api/` y `02-tarjeta-viva-web/` permanecen 100% intactos.

---

## 1. Lista Cerrada de Archivos y Propiedad de Agentes

### Agente 01 · Orquestador de Arquitectura
- `.agent/README.md`
- `.agent/agents/01-orquestador-arquitectura.md`
- `.agent/agents/02-identidad-seguridad-datos.md`
- `.agent/agents/03-backend-colas-asincronas.md`
- `.agent/agents/09-qa-carga-devops.md`
- `.agent/skills/*.md` (7 skills normativos)
- `schemas/v2/SmartCardAssetContract.v2.schema.json`
- `schemas/v2/OlimpoProvisionEnvelope.v2.schema.json`
- `schemas/v2/PaymentVerification.v1.schema.json`
- `docs/v2/FASE1_PLAN.md`
- `docs/v2/DECISIONS.md`

### Agente 02 · Identidad, Seguridad y Datos
- `v2/__init__.py`
- `v2/config.py`
- `v2/db/__init__.py`
- `v2/db/session.py`
- `v2/models/__init__.py`
- `v2/models/types.py`
- `v2/models/entities.py`
- `v2/models/deduplication.py`
- `v2/auth/__init__.py`
- `v2/auth/roles.py`
- `v2/auth/google_jwt.py`
- `v2/auth/rbac.py`
- `v2/alembic.ini`
- `v2/migrations/env.py`
- `v2/migrations/script.py.mako`
- `v2/migrations/versions/0001_phase1_core_tables.py`

### Agente 03 · Backend & Colas Asíncronas
- `v2/services/__init__.py`
- `v2/services/r2/__init__.py`
- `v2/services/r2/client.py`
- `v2/celery_app.py`
- `v2/workers/__init__.py`
- `v2/workers/vision.py`
- `v2/workers/extractor.py`
- `v2/workers/tasks.py`
- `v2/api/__init__.py`
- `v2/api/schemas.py`
- `v2/api/deps.py`
- `v2/api/routes/__init__.py`
- `v2/api/routes/intake.py`
- `v2/api/routes/payments.py`
- `v2/main.py`

### Agente 09 · QA, Carga y DevOps
- `v2/requirements.txt`
- `v2/requirements-dev.txt`
- `v2/.env.example`
- `v2/api/Dockerfile`
- `v2/worker/Dockerfile`
- `v2/docker-compose.yml`
- `.github/workflows/v2-ci.yml`
- `v2/tests/conftest.py`
- `v2/tests/security/test_rbac_zero_trust.py`
- `v2/tests/e2e_intake/test_intake_pipeline.py`
- `v2/tests/antifraud/test_payments_antifraud.py`
- `v2/tests/concurrency/test_commit_concurrency.py`

---

## 2. Impacto en Base de Datos (PostgreSQL + PostGIS / SQLite QA)
Migración versionada `0001_phase1_core_tables` (`upgrade` + `downgrade`):
1. `users_auth`: `id`, `google_sub` (`UNIQUE`), `email` (`UNIQUE`), `role`, `status` (`ACTIVE`/`SUSPENDED`), `zone_id`, `linked_whatsapp` (`UNIQUE` nullable E.164), `merchant_id` (nullable).
2. `vertical_registry`: `vertical_code` (PK), `webhook_url`, `is_active`, `routing_mode` (`IMMEDIATE`/`DEFERRED_LABS`). Seed inicial con los 9 verticales activos (`OptiAbarrotes`, `OptiClean`, `OptiHuevos`, `OptiZapatos`, `OptiGastro`, `OptiSalud`, `OptiBelleza`, `OptiModa`, `OptiTech`) + `PENDING_LABS` (`DEFERRED_LABS`).
3. `merchants_master`: `id`, `business_name`, `normalized_name` (idx), `whatsapp_e164` (`UNIQUE` nullable), `ruc` (idx nullable), `zone_id` (idx), `geo` (`Geography(POINT, 4326)` en PostGIS + índice GIST / `TEXT` WKT + Haversine en SQLite QA), `lat`, `lng`, `target_vertical`, `automation_score`. Deduplicación multi-clave: `whatsapp_e164` -> `ruc` -> `(normalized_name, zone_id)` -> proximidad `<= 50 m`.
4. `ingestion_jobs`: `id`, `user_id` (FK), `idempotency_key` (`UNIQUE`), `asset_type`, `status`, `r2_raw_key`, `zone_id`, `merchant_id` (FK nullable), `rejection_reason`, `result_payload` (JSON).
5. `payment_verifications`: `id`, `idempotency_key` (`UNIQUE`), `merchant_id`, `method` (`CULQI`/`YAPE`/`PLIN`), `amount_pen`, `currency` (`PEN`), `status`, `culqi_event_id` (`UNIQUE` nullable), `operation_hash` (`UNIQUE` nullable SHA-256 hex 64), `voucher_object_key` (`vouchers/*`), `approved_by_user_id` (FK nullable), `approved_at_utc`.

---

## 3. Impacto en Contratos (`schemas/v2/`)
- `SmartCardAssetContract` (`2.0.0`): valida la salida publicada en `cards/*` + `crops/*` y el soporte multi-formato sin proporción `1.6:1` forzada (`BUSINESS_CARD_HORIZONTAL`, `BUSINESS_CARD_VERTICAL`, `BUSINESS_CARD_SQUARE`, `BROCHURE_FLYER`, `CATALOG_FILE`, `FREE_PHOTO`).
- `OlimpoProvisionEnvelope` (`2.0.0`): firma `HMAC-SHA256` (`X-Olimpo-Signature: sha256=...`) hacia los 9 verticales activos y cola diferida `PENDING_LABS` (`DEFERRED_LABS_1_2H`).
- `PaymentVerification` (`1.0.0`): estado `VERIFIED_AUTOMATIC` exclusivo de webhook Culqi firmado, `PENDING_MANUAL_REVIEW` -> `VERIFIED_MANUAL_HASH` / `DUPLICATE_VOUCHER_BLOCKED` con `operation_hash` SHA-256 único para Yape/Plin.

---

## 4. Criterios de Aceptación Numéricos (Validados por Agente 09)
- **Latencia HTTP `POST /api/v2/intake/commit`:** p95 `< 150 ms` bajo carga concurrente de 50 envíos simultáneos (`0` deadlocks, `0` respuestas `5xx`, todas `202 Accepted`).
- **Memoria en Workers:** `1024m–2048m` (`WORKER_MEM_LIMIT` por defecto `1536m`) en `v2/docker-compose.yml` con `--max-tasks-per-child=50` y liberación explícita `del` + `gc.collect()` en `try/finally`.
- **Cola Diferida `q_labs_deferred`:** `countdown` verificado en rango `[3600, 7200]` segundos cuando `target_vertical == "PENDING_LABS"`.
- **Seguridad Zero-Trust:** `100%` de endpoints bajo `/api/v2/` (salvo `/health` y `/payments/culqi/webhook` protegido por HMAC) devuelven `401` sin JWT Google válido y `403` ante rol/propiedad inválida; pre-filtro WhatsApp no vinculado responde `403 UNREGISTERED_SENDER`.
- **Compuerta de Calidad:** `pytest v2/tests -v` `100% PASS`, `alembic upgrade head && alembic downgrade -1 && alembic upgrade head` `PASS`, `ruff check v2/` `0` errores y `docker compose -f v2/docker-compose.yml config` `PASS`.

---

## 5. Estrategia de Rollback y Aislamiento v1.0
- Toda la Fase 1 vive aislada en la rama `v2-ecosystem` bajo `.agent/`, `schemas/v2/`, `docs/v2/` y `v2/`.
- `git diff main -- 01-ingesta-api 02-tarjeta-viva-web` debe retornar vacío en todo momento.
- Rollback instantáneo de esquema: `alembic downgrade base` o abandono/recreación de rama sin impacto alguno en `main` ni producción v1.0.
