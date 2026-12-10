# OLIMPO-INGESTA-V2 · Plan de Implementación Fase 2 (Cerebro Clínico y Bus de Provisión)

- **Estado:** APROBADO (`Agente 01` redacta · `Agente 09` valida criterios verificables)
- **Rama:** `v2-ecosystem`
- **Aislamiento v1.0:** `01-ingesta-api/` y `02-tarjeta-viva-web/` permanecen 100% intactos (`git diff main -- 01-ingesta-api 02-tarjeta-viva-web` vacío).

---

## 1. Lista Cerrada de Archivos y Propiedad de Agentes

### Agente 01 · Orquestador de Arquitectura
- `.agent/README.md` (activación de Fase 2: agentes `01, 02, 03, 04, 09` y 9 skills)
- `.agent/agents/04-vision-ia-triaje.md`
- `.agent/skills/adaptive-vision-pipeline.md`
- `.agent/skills/digital-maturity-auditor.md`
- `schemas/v2/master_audit_template.json` (`MASTER-AUDIT-2026-Q4`)
- `docs/v2/FASE2_PLAN.md`
- `docs/v2/DECISIONS.md`

### Agente 02 · Identidad, Seguridad y Datos
- `v2/models/entities.py` (tablas `diagnostic_audits`, `smart_cards`, `provisioning_events`)
- `v2/models/__init__.py`
- `v2/migrations/versions/0002_phase2_diagnostic_cards_provisioning.py` (`upgrade` + `downgrade`)

### Agente 04 · Visión Adaptativa, Triaje IA y Auditoría Digital
- `v2/workers/vision/__init__.py`
- `v2/workers/vision/pipeline.py` (calidad previa Laplaciana, multi-formato sin proporción `1.6:1` forzada, guardia anti-recorte de texto puro y `finally` con `del` + `gc.collect()`)
- `v2/workers/parsers/__init__.py`
- `v2/workers/parsers/catalog_parser.py` (parsers `.xlsx`, `.csv` 400+ filas y `.pdf` base sin importar `cv2`)
- `v2/workers/triage/__init__.py`
- `v2/workers/triage/classifier.py` (compuerta comercial estricta con `gemini-2.5-flash-lite`, `ALLOW_DEMO_FALLBACK=false`, umbral `confidence >= 0.80`, rechazo temprano `REJECTED_OUT_OF_SCOPE` / `REJECTED_UNREADABLE`)
- `v2/workers/auditor/__init__.py`
- `v2/workers/auditor/engine.py` (cálculo determinista 0–100 desde `schemas/v2/master_audit_template.json`, niveles 0–3, brechas, prioridades `HIGH -> MEDIUM -> LOW`, `partial_pen` / `integral_pen`)
- `v2/workers/auditor/contracts.py` (ensamblaje y validación `jsonschema` contra `SmartCardAssetContract.v2.schema.json` y `OlimpoProvisionEnvelope.v2.schema.json`)

### Agente 03 · Backend & Colas Asíncronas
- `v2/services/provisioning/__init__.py`
- `v2/services/provisioning/dispatcher.py` (cliente HTTP HMAC-SHA256 hacia `Opti[NN]`, `X-Olimpo-Signature` + `X-Idempotency-Key`, reintentos exponenciales y DLQ)
- `v2/workers/tasks.py` (orquestación completa: parsers sin OpenCV, visión con rechazo temprano, triaje estricto, auditoría determinista, persistencia en DB y despacho HMAC o cola diferida `q_labs_deferred` 3600–7200 s)
- `v2/api/schemas.py` (extensión de `JobStatusResponse` con resumen de diagnóstico y evento de provisión)
- `v2/api/routes/intake.py` (`GET /api/v2/intake/jobs/{job_id}` enriquecido)
- `v2/api/routes/cards.py` (`GET /api/v2/cards/{slug}` lectura pública controlada solo para `visibility == "PUBLIC_PUBLISHED"`)
- `v2/api/routes/__init__.py` y `v2/main.py`

### Agente 09 · QA, Carga y DevOps
- `v2/requirements.txt` (agrega `openpyxl` y `pypdf`)
- `v2/tests/conftest.py` (generación de tarjeta sintética nítida para el gate de nitidez)
- `v2/tests/phase2/__init__.py`
- `v2/tests/phase2/test_vision_and_triage.py`
- `v2/tests/phase2/test_catalog_parsers.py`
- `v2/tests/phase2/test_maturity_auditor.py`
- `v2/tests/phase2/test_provisioning_and_public_cards.py`

---

## 2. Impacto en Base de Datos (`0002_phase2_diagnostic_cards_provisioning`)
Tres tablas nuevas en PostgreSQL (Supabase) / SQLite QA con migración reversible:
1. `diagnostic_audits`: persistencia inmutable de `template_version`, `automation_score` (`0..100`), `maturity_level`, `checklist_json`, `missing_channels_json`, `recommended_services_json`, `partial_pen` y `integral_pen`.
2. `smart_cards`: registro de Tarjetas Digitales Inteligentes con `card_id` `UNIQUE`, `slug` `UNIQUE`, `target_vertical`, `routing_status`, `visibility` (`PUBLIC_PUBLISHED` / `UNLISTED` / `PRIVATE_DRAFT`) y `contract_payload_json`.
3. `provisioning_events`: bitácora de despacho con `event_id` `UNIQUE`, `idempotency_key` `UNIQUE`, `routing_mode`, `envelope_payload_json`, `delivery_status` (`PENDING`, `DELIVERED`, `SCHEDULED_LABS`, `RETRYING`, `DEAD_LETTER`), `http_status_code`, `external_tenant_id`, `scheduled_for_utc`, `attempts` y `last_error`.

---

## 3. Impacto en Contratos (`schemas/v2/`)
- Se incorpora `schemas/v2/master_audit_template.json` (`template_version = "MASTER-AUDIT-2026-Q4"`) como única fuente de pesos (`20+20+15+20+10+15 = 100`), bandas de madurez y tarifario referencial en PEN (`15%` de descuento integral).
- Los esquemas `SmartCardAssetContract.v2.schema.json` (`2.0.0`), `OlimpoProvisionEnvelope.v2.schema.json` (`2.0.0`) y `PaymentVerification.v1.schema.json` (`1.0.0`) no sufren rupturas ni requieren cambio de versión mayor.

---

## 4. Criterios de Aceptación Numéricos
- **Rechazo temprano sin consumo IA:** imágenes por debajo del umbral de nitidez/tamaño retornan `REJECTED_UNREADABLE` con `0` llamadas a Gemini; spam/invitaciones sociales retornan `REJECTED_OUT_OF_SCOPE` con `0` escrituras en R2 público.
- **Integridad geométrica y de SKUs:** tarjetas verticales preservan `height > width` (`BUSINESS_CARD_VERTICAL`), `FREE_PHOTO` ejecuta `0` homografías, y bloques de texto puro generan `0` objetos en `crops/*`.
- **Catálogos masivos sin OpenCV:** `.xlsx` y `.csv` de `>= 400` filas procesados al `100%` en `v2/workers/parsers/` con `0` llamadas a `cv2`.
- **Determinismo del Auditor:** `100%` de coincidencia matemática entre `checklist_json`, `automation_score` (`0..100`), `maturity_level`, `missing_channels`, `partial_pen` y `integral_pen`.
- **Provisión y Cola Diferida:** despacho HTTP con firma `X-Olimpo-Signature: sha256=...`, `max_attempts = 3` antes de `DEAD_LETTER`, y `countdown` en `[3600, 7200]` segundos en `q_labs_deferred` cuando `target_vertical == "PENDING_LABS"` o `confidence_score < 0.80`.
- **Calidad y Regresión:** `pytest v2/tests -v` `100% PASS` (Fase 1 + Fase 2), `alembic upgrade head && alembic downgrade -1 && alembic upgrade head` `PASS`, `ruff check v2/` `0` errores, `docker compose -f v2/docker-compose.yml config` `PASS`, `p95 < 150 ms` preservado en `commit`.

---

## 5. Estrategia de Rollback y Aislamiento v1.0
- Rollback de esquema mediante `alembic downgrade 0001_phase1_core_tables` sin pérdida de tablas base ni afectación de la rama `main`.
- Ningún archivo dentro de `01-ingesta-api/` ni `02-tarjeta-viva-web/` es modificado ni referenciado.
