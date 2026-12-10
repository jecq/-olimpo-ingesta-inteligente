# OLIMPO-INGESTA-V2 · Plan de Implementación Fase 3 (Web v2, Merchant CMS y Omnicanalidad)

- **Estado:** APROBADO (`Agente 01` redacta · `Agente 09` valida criterios verificables)
- **Rama:** `v2-ecosystem`
- **Aislamiento v1.0:** `01-ingesta-api/` y `02-tarjeta-viva-web/` permanecen 100% intactos (`git diff main -- 01-ingesta-api 02-tarjeta-viva-web` vacío).

---

## 1. Lista Cerrada de Archivos y Propiedad de Agentes

### Agente 01 · Orquestador de Arquitectura
- `.agent/README.md` (activación de Fase 3: agentes `01, 02, 03, 04, 05, 07, 09` y 11 skills)
- `.agent/agents/05-frontend-web-cms.md`
- `.agent/agents/07-integraciones-omnicanal.md`
- `.agent/skills/web-cms-static-export.md`
- `.agent/skills/omnichannel-whatsapp-guard.md`
- `docs/v2/FASE3_PLAN.md`
- `docs/v2/DECISIONS.md` (ADR-009..011)

### Agente 02 · Identidad, Seguridad y Datos
- `v2/models/entities.py` (`MerchantMaster.owner_user_id` FK a `users_auth.id`)
- `v2/migrations/versions/0003_phase3_merchant_ownership.py` (`upgrade` + `downgrade` usando `batch_alter_table`)
- `v2/auth/rbac.py` y `v2/auth/__init__.py` (`assert_merchant_access`)

### Agente 03 · Backend & Colas Asíncronas
- `v2/config.py` (`allowed_origins`, `cors_origin_list`)
- `v2/main.py` (`CORSMiddleware` + `cms_router`)
- `v2/api/schemas.py` (`PresignVoucherRequest`, `PresignVoucherResponse`, `CmsCardItemUpdate`, `CmsCardPatchRequest`, `CmsCardSummary`, `CmsPaymentItem`)
- `v2/api/routes/payments.py` (`POST /api/v2/payments/yape-plin/presign-voucher` hacia `vouchers/*` privado)
- `v2/api/routes/cms.py` (`GET /api/v2/cms/cards`, `PATCH /api/v2/cms/cards/{slug}`, `GET /api/v2/cms/cards/{slug}/diagnostic`, `GET /api/v2/cms/payments`)
- `v2/api/routes/__init__.py`

### Agente 05 · Frontend Web v2 y Merchant CMS (`v2/web/**`)
- `v2/web/package.json`, `v2/web/tsconfig.json`, `v2/web/tailwind.config.ts`, `v2/web/postcss.config.mjs`
- `v2/web/next.config.ts` (`output: "export"`, `trailingSlash: true`, `images: { unoptimized: true }`)
- `v2/web/wrangler.toml`, `v2/web/public/_redirects`, `v2/web/.env.example`
- `v2/web/src/types/v2.ts`, `v2/web/src/lib/auth.ts`, `v2/web/src/lib/api.ts`
- `v2/web/src/app/layout.tsx`, `v2/web/src/app/globals.css`, `v2/web/src/components/Navbar.tsx`
- `v2/web/src/app/page.tsx`, `v2/web/src/app/login/page.tsx`, `v2/web/src/app/upload/page.tsx`
- `v2/web/src/app/c/[slug]/page.tsx`, `v2/web/src/app/c/[slug]/PublicCardView.tsx`
- `v2/web/src/app/cms/page.tsx`, `v2/web/src/components/VoucherVerifyDialog.tsx`

### Agente 07 · Integraciones Omnicanal (`v2/integrations/**`)
- `v2/integrations/n8n/whatsapp_intake_workflow.json`
- `v2/integrations/opti_adapter/__init__.py`, `verifier.py`, `router.py`
- `v2/integrations/README.md`

### Agente 09 · QA, Carga y DevOps
- `v2/.env.example` (agrega `ALLOWED_ORIGINS`)
- `.github/workflows/v2-ci.yml` (agrega `pytest v2/tests/phase3 -v` + build/typecheck `v2/web`)
- `v2/tests/phase3/__init__.py`
- `v2/tests/phase3/test_cms_and_vouchers.py`
- `v2/tests/phase3/test_integrations_omnichannel.py`

---

## 2. Impacto en Base de Datos (`0003_phase3_merchant_ownership`)
- `merchants_master`: nueva columna `owner_user_id` (`VARCHAR(64)`, nullable, indexada `ix_merchants_master_owner_user_id`, FK a `users_auth.id`), migrada de forma reversible mediante `op.batch_alter_table` para compatibilidad completa en PostgreSQL y SQLite.

---

## 3. Impacto en Contratos y Endpoints
- Los esquemas `SmartCardAssetContract.v2.schema.json`, `OlimpoProvisionEnvelope.v2.schema.json`, `PaymentVerification.v1.schema.json` y `master_audit_template.json` permanecen sin cambios estructurales; `PATCH /api/v2/cms/cards/{slug}` revalida obligatoriamente cada edición contra `SmartCardAssetContract.v2.schema.json`.
- Endpoints añadidos: `GET /api/v2/cms/cards`, `PATCH /api/v2/cms/cards/{slug}`, `GET /api/v2/cms/cards/{slug}/diagnostic`, `GET /api/v2/cms/payments` y `POST /api/v2/payments/yape-plin/presign-voucher`.

---

## 4. Criterios de Aceptación Numéricos
- **RBAC CMS y Vouchers:** `COMERCIANTE_TITULAR` A intentando leer/editar tarjeta o listar/aprobar pagos del comercio B recibe `403` en el `100%` de intentos; URLs de voucher expiran en `<= 300 s` y residen exclusivamente en `vouchers/*`.
- **Anti-Fraude:** Envío duplicado Yape/Plin bloqueado con `409 DUPLICATE_VOUCHER_BLOCKED`; aprobación manual persiste `VERIFIED_MANUAL_HASH` + bitácora completa.
- **Omnicanal y HMAC `Opti[NN]`:** Workflow n8n ejecuta `/api/v2/intake/whatsapp/prefilter` antes de descargar medios y contiene `0` secretos literales; adaptador `Opti[NN]` rechaza firma inválida con `401` (`hmac.compare_digest`), valida contra `OlimpoProvisionEnvelope.v2.schema.json` (`200`) y deduplica por `X-Idempotency-Key`.
- **Exportación Estática Web v2:** `npx tsc --noEmit` (`0` errores), `npm run build` (`PASS`), generando `v2/web/out/_redirects`, `v2/web/out/c/_/index.html` y `v2/web/out/cms/index.html`.
- **Regresión y CI:** `pytest v2/tests -v` `100% PASS`, `alembic upgrade head && alembic downgrade -1 && alembic upgrade head` (`0001..0003`) `PASS`, `ruff check v2/` `0` errores, `docker compose -f v2/docker-compose.yml config` `PASS`.

---

## 5. Estrategia de Rollback y Aislamiento v1.0
- Rollback de esquema con `alembic downgrade 0002_phase2_diagnostic_cards_provisioning`.
- Cero cambios en `01-ingesta-api/`, `02-tarjeta-viva-web/`, `03-app-campo-flutter/` y `render.yaml`.
