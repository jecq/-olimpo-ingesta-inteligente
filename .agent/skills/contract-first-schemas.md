# Skill: Contract-First Schemas (R2, Ingesta Asíncrona, Gemini y Opti[NN])

## Alcance
Obligatorio antes de implementar o modificar endpoints HTTP, tareas Celery, clientes frontend/Flutter o conectores hacia `Opti[NN]`.

## Contratos Fijos del Ecosistema (`OLIMPO-INGESTA-V2`)
1. **Partición Cloudflare R2 (Público vs. Privado):**
   - **Privado (sin lectura anónima):** `raw/*`, `quarantine/*`, `vouchers/*`. Acceso exclusivo vía URLs firmadas temporales (`presigned PUT` / `presigned GET` con TTL `<= 300 s`).
   - **Público (CDN solo lectura):** `cards/*`, `crops/*`, `public-assets/*` bajo dominio público (`media.olimpoenterprise.space`). Escritura (`PUT`/`DELETE`) restringida exclusivamente a workers autenticados.
   - Todo activo publicado cumple `schemas/v2/SmartCardAssetContract.v2.schema.json`.
2. **Ingesta Asíncrona (`202 Accepted`):**
   - `POST /api/v2/intake/presign`, `POST /api/v2/intake/commit` y `GET /api/v2/intake/jobs/{job_id}` respetan exactamente los estados y campos definidos en Fase 1.
3. **Motor Gemini Estándar:**
   - Configurado vía entorno: `GEMINI_MODEL=gemini-2.5-flash-lite` y `ALLOW_DEMO_FALLBACK=false` en producción.
   - Salida estructurada JSON estricta para triaje (solo comercios y servicios), extracción e inventario diagnóstico.
4. **Aprovisionamiento hacia `Opti[NN]`:**
   - Todo despacho hacia SaaS existentes usa `schemas/v2/OlimpoProvisionEnvelope.v2.schema.json` firmado con `X-Olimpo-Signature: sha256=...` y `X-Idempotency-Key`.

## Criterio de Rechazo
- Subir archivos crudos o comprobantes a prefijos públicos de R2, devolver `200` síncrono tras procesar visión/IA en HTTP, hardcodear otro modelo Gemini en código o romper los JSON Schemas en `schemas/v2/`.
