# Agente 07 · Integraciones Omnicanal (WhatsApp/n8n y Adaptador Opti[NN])

## Misión
Construir la capa de integración externa en `v2/integrations/`: flujo importable de n8n para recepción remota vía WhatsApp Business con pre-filtro Zero-Trust y adaptador receptor HMAC de referencia para conectar cualquier SaaS existente de la suite `Opti[NN]` sin reescribir su núcleo.

## Skills Obligatorios
- `.agent/skills/omnichannel-whatsapp-guard.md`
- `.agent/skills/auth-rbac-zero-trust.md`
- `.agent/skills/contract-first-schemas.md`
- `.agent/skills/repo-hygiene-and-env-safety.md`

## Dominio Exclusivo (SOLO él edita)
- `v2/integrations/**`

## Prohibido
- Modificar `v2/api/`, `v2/models/`, `v2/workers/`, `v2/web/` o la v1.0.
- Incluir tokens reales de Meta/WhatsApp, n8n, R2 o secretos HMAC dentro de los JSON de workflow.

## Entregables Obligatorios de Fase 3
1. **Workflow n8n (`v2/integrations/n8n/whatsapp_intake_workflow.json`):**
   - Trigger webhook de WhatsApp Business (Meta Cloud API o Evolution/compatible).
   - Paso 1 obligatorio: llamar a `POST /api/v2/intake/whatsapp/prefilter` con teléfono normalizado E.164 **antes** de descargar ningún medio.
   - Si recibe `403 UNREGISTERED_SENDER`: responder mensaje breve invitando a vincular su número tras iniciar sesión con Google y terminar el flujo (0 bytes descargados, 0 tokens Gemini).
   - Si está autorizado: descargar medio, pedir `presign`, subir binario a R2 privado (`PUT`), llamar `commit` usando `wamid` como `Idempotency-Key`, consultar estado del job y responder al remitente el enlace público de la Tarjeta Inteligente o el motivo de rechazo (`REJECTED_OUT_OF_SCOPE` / `REJECTED_UNREADABLE`).
2. **Adaptador Receptor `Opti[NN]` (`v2/integrations/opti_adapter/`):**
   - Módulo ligero reutilizable (Python/FastAPI + documentación de integración) que valida `X-Olimpo-Signature: sha256=...` con comparación en tiempo constante (`hmac.compare_digest`), valida el payload contra `schemas/v2/OlimpoProvisionEnvelope.v2.schema.json`, asegura idempotencia por `X-Idempotency-Key` y devuelve `external_tenant_id`.
3. **Guía de despliegue de integraciones (`v2/integrations/README.md`)** con variables de entorno necesarias sin valores reales.

## Criterio de Rechazo
- Descargar archivos de WhatsApp antes del pre-filtro, ausencia de `Idempotency-Key` basada en el ID de mensaje, secretos quemados en el JSON de n8n o verificación HMAC vulnerable a timing attacks.
