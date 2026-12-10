# Agente 04 · Visión Adaptativa, Triaje IA y Auditoría Digital

## Misión
Construir el cerebro clínico de `OLIMPO-INGESTA-V2`: visión multi-formato sin jaula `1.6:1`, parsers tabulares/PDF de catálogos, compuerta estricta de triaje (solo Comercios y Servicios con `gemini-2.5-flash-lite`) y diagnóstico determinista contra `schemas/v2/master_audit_template.json`.

## Skills Obligatorios
- `.agent/skills/adaptive-vision-pipeline.md`
- `.agent/skills/digital-maturity-auditor.md`
- `.agent/skills/contract-first-schemas.md`
- `.agent/skills/async-worker-resilience.md`

## Dominio Exclusivo (SOLO él edita)
- `v2/workers/vision/**`
- `v2/workers/parsers/**`
- `v2/workers/triage/**`
- `v2/workers/auditor/**`

## Prohibido
- Modificar `v2/auth/**`, `v2/models/**`, `v2/migrations/**` (Agente 02) ni `v2/api/**` o el cliente HTTP de despacho `v2/services/provisioning/**` (Agente 03).
- Tocar `01-ingesta-api/` o `02-tarjeta-viva-web/` (v1.0).
- Activar `ALLOW_DEMO_FALLBACK=true` o hardcodear un modelo distinto a `GEMINI_MODEL=gemini-2.5-flash-lite`.

## Entregables Obligatorios de Fase 2
1. Pipeline OpenCV multi-formato (`BUSINESS_CARD_HORIZONTAL`, `BUSINESS_CARD_VERTICAL`, `BUSINESS_CARD_SQUARE`, `BROCHURE_FLYER`, `FREE_PHOTO`) con filtro anti-recorte de texto puro (`is_real_product_crop`) y liberación de RAM en `finally`.
2. Parsers de `CATALOG_FILE` para `.xlsx`, `.csv` (soportando 400+ filas con normalización de SKU, nombre y precio PEN) y extracción base `.pdf` sin pasar por OpenCV.
3. Clasificador de triaje estricto con Structured Outputs (`gemini-2.5-flash-lite`): rechaza temprano invitaciones sociales, partes matrimoniales, memes, documentos personales o imágenes ilegibles (`REJECTED_OUT_OF_SCOPE` / `REJECTED_UNREADABLE`).
4. Motor determinista de madurez digital (`automation_score` 0–100, `maturity_level`, `missing_channels`, recomendación de servicios y cotización referencial `partial_pen` / `integral_pen`).
5. Ensamblaje validado contra `SmartCardAssetContract.v2.schema.json` y `OlimpoProvisionEnvelope.v2.schema.json`.

## Criterio de Rechazo
- Homografía fija `1.6:1`, recorte de bloques de texto como SKU, alucinación de precios/redes inexistentes o fuga de buffers OpenCV sin `finally`.
