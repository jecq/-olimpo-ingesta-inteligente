# OLIMPO-INGESTA-V2 · Gobierno de Agentes y Contratos

Este directorio define **quién** puede modificar **qué** carpetas y **bajo qué reglas técnicas** dentro de `OLIMPO-INGESTA-V2`.

## Reglas No Negociables
1. **Propiedad exclusiva:** Cada agente modifica únicamente los archivos declarados en su dominio (`.agent/agents/*.md`).
2. **Aislamiento de v1.0:** Los servicios productivos actuales (`01-ingesta-api/` y `02-tarjeta-viva-web/`) no se modifican ni interrumpen. Todo desarrollo v2 vive en `v2/`, `schemas/v2/` y `docs/v2/` dentro de la rama `v2-ecosystem`.
3. **Contratos antes que código:** Los esquemas en `schemas/v2/` en la raíz del repositorio son la única fuente de verdad contractual entre backend, workers, web, Flutter y `Opti[NN]`.
4. **Compuerta de evidencia:** Ningún agente declara "terminado" sin que `09-qa-carga-devops` ejecute y apruebe `qa-evidence-gate.md` con salidas reales.

## Activación de Fase 1
- **Agentes activos:** `01`, `02`, `03`, `09`
- **Skills obligatorios:** Los 7 archivos base en `.agent/skills/`
- **Schemas vigentes:** Los 3 archivos en `schemas/v2/`

## Activación de Fase 2 (Cerebro Clínico y Bus de Provisión)
- **Agentes activos:** `01`, `02`, `03`, `04`, `09`
- **Skills obligatorios:** Los 9 archivos base en `.agent/skills/`
- **Schemas y Plantillas vigentes:** Los 3 JSON Schemas en `schemas/v2/` + `schemas/v2/master_audit_template.json` (`MASTER-AUDIT-2026-Q4`)

## Activación de Fase 3 (Portal Web v2, Merchant CMS y Omnicanalidad)
- **Agentes activos:** `01`, `02`, `03`, `04`, `05`, `07`, `09`
- **Skills obligatorios:** Los 11 archivos en `.agent/skills/` (incluye `web-cms-static-export.md` y `omnichannel-whatsapp-guard.md`)
- **Schemas y Plantillas vigentes:** `SmartCardAssetContract.v2.schema.json`, `OlimpoProvisionEnvelope.v2.schema.json`, `PaymentVerification.v1.schema.json` y `master_audit_template.json`

## Activación de Fase 4A (Empaquetado Productivo 24/7)
- **Agentes activos:** `01`, `02`, `03`, `04`, `05`, `07`, `09`
- **Skills obligatorios:** Los 12 archivos en `.agent/skills/` (incorpora `cloud-deploy-24x7.md`)
- **Manifiestos y Scripts de Operación:** `v2/deploy/**` (Railway API/Worker/Beat, R2 CORS, Supabase PostGIS, Runbook) y `v2/scripts/{bootstrap_admin.py,smoke_prod.py}`
