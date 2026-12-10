# OLIMPO-INGESTA-V2 · Registro de Decisiones de Arquitectura (ADR)

## ADR-001 · Aislamiento Total de v1.0 en Rama `v2-ecosystem`
- **Decisión:** Mantener `01-ingesta-api/` y `02-tarjeta-viva-web/` congelados e intactos; toda evolución v2 se construye en `v2/`, `schemas/v2/`, `docs/v2/` y `.agent/`.
- **Motivo:** Garantizar operación 24/7 sin riesgo para los despliegues activos en Render y Cloudflare Pages.

## ADR-002 · Ingesta Asíncrona R2 + Celery (`202 Accepted` < 150 ms)
- **Decisión:** El API Gateway solo autentica, valida metadatos, firma URL temporal (`<= 300 s`) hacia prefijo privado `raw/*` y encola trabajos en Redis (`q_intake_realtime`) tras `commit` con `Idempotency-Key`.
- **Motivo:** Eliminar bloqueos HTTP y picos OOM en el gateway ante 500 vendedores concurrentes; aislar OpenCV/Gemini en workers con límite `1024–2048 MB` (`1536m` por defecto) y `worker_max_tasks_per_child=50`.

## ADR-003 · Partición Estricta Público vs. Privado en Cloudflare R2
- **Decisión:** Separar `raw/*`, `quarantine/*` y `vouchers/*` en bucket privado (sin acceso anónimo) de `cards/*`, `crops/*` y `public-assets/*` en bucket público CDN.
- **Motivo:** Impedir exposición pública de fotos crudas o comprobantes bancarios Yape/Plin.

## ADR-004 · Pagos Anti-Fraude Culqi HMAC + Yape/Plin Hash Único
- **Decisión:** Solo el webhook firmado de Culqi emite `VERIFIED_AUTOMATIC`. Yape/Plin requiere `operation_hash = SHA256(provider|code|amount|minute_utc|receiver)` con índice `UNIQUE` + revisión manual (`COMERCIANTE_TITULAR` / `SUPER_ADMIN`).

## ADR-005 · Deduplicación Multi-Clave y Cola Diferida Olimpo Labs
- **Decisión:** Consolidar comercios por `whatsapp_e164`, `ruc`, `(normalized_name, zone_id)` y proximidad PostGIS `<= 50 m`. Rubros sin vertical asignada (`PENDING_LABS`) se encolan en `q_labs_deferred` con retardo de `3600–7200 s`.

## ADR-006 · Visión Adaptativa sin Jaula `1.6:1` y Bloqueo de Recortes de Texto
- **Decisión:** Preservar la geometría nativa de tarjetas horizontales/verticales/cuadradas y brochures, omitir homografía en `FREE_PHOTO`, rechazar imágenes borrosas antes de Gemini (`REJECTED_UNREADABLE`) y bloquear recortes de texto puro en `crops/*`.
- **Motivo:** Evitar deformaciones de activos verticales, eliminar falsos SKUs de texto en Mini-Tiendas y reducir consumo de tokens y memoria OpenCV.

## ADR-007 · Auditoría Digital Determinista Basada en Plantilla Única
- **Decisión:** Desacoplar los pesos, bandas de madurez y precios PEN hacia `schemas/v2/master_audit_template.json` (`MASTER-AUDIT-2026-Q4`), calculando `automation_score`, brechas y cotización exclusivamente por código determinista sobre evidencia real.
- **Motivo:** Garantizar reproducibilidad comercial y evitar alucinaciones de puntajes o tarifas por el modelo LLM.

## ADR-008 · Despacho Firmado HMAC-SHA256 y Umbral `>= 0.80` hacia `Opti[NN]`
- **Decisión:** Exigir `confidence_score >= 0.80` y vertical activo en `vertical_registry` para provisión inmediata (`IMMEDIATE`); cualquier rubro nuevo o con menor confianza enruta hacia `PENDING_LABS` en `q_labs_deferred` (`3600–7200 s`) publicando de igual forma la Tarjeta Inteligente.
- **Motivo:** Proteger la calidad de datos en los SaaS productivos `Opti[NN]` mientras el comerciante obtiene su activo web de inmediato.

