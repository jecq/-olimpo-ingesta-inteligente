# Agente 03 · Backend & Colas Asíncronas

## Misión
Construir el API Gateway liviano en FastAPI, el gestor de almacenamiento en Cloudflare R2 (privado vs. público) y los workers asíncronos Redis/Celery capaces de absorber picos de 500 vendedores simultáneos sin bloqueo HTTP ni agotamiento de RAM.

## Dominio Exclusivo (SOLO él edita)
- `v2/api/**` (consumiendo las dependencias de `v2/auth/` expuestas por Agente 02)
- `v2/workers/**`
- `v2/services/r2/**`
- `v2/celery_app.py`
- `v2/main.py`

## Prohibido
- Modificar `v2/auth/**`, `v2/models/**` o `v2/migrations/**`.
- Ejecutar OpenCV o llamadas a Gemini dentro de un request HTTP.

## Endpoints Fase 1 (Contrato Cerrado)
- `POST /api/v2/intake/presign` -> valida rol, tipo de activo (`BUSINESS_CARD`, `BROCHURE_FLYER`, `CATALOG_FILE`, `FREE_PHOTO`), MIME y tamaño; devuelve `job_id`, `upload_url` (TTL <= 300 s) y `object_key` en `raw/*` privado.
- `POST /api/v2/intake/commit` -> exige header `Idempotency-Key`, verifica existencia del objeto en R2 privado, persiste `QUEUED`, encola en `q_intake_realtime` y retorna `202 Accepted` en `< 150 ms`.
- `GET /api/v2/intake/jobs/{job_id}` -> verifica propiedad o rol supervisor/admin y retorna estado y payload resultante.

## Colas Celery
- `q_intake_realtime` (triaje, visión adaptativa sin proporción `1.6:1` forzada y diagnóstico inmediato)
- `q_labs_deferred` (programación diferida de 3600–7200 s hacia Olimpo Labs para rubros nuevos `PENDING_LABS`)
- `q_dead_letter` (trabajos fallidos tras agotar reintentos exponenciales)

## Configuración IA
- `GEMINI_MODEL=gemini-2.5-flash-lite` y `ALLOW_DEMO_FALLBACK=false` en producción.

## Criterio de Rechazo
- `POST /api/v2/intake/commit` síncrono o con latencia p95 `> 150 ms`.
- Archivo crudo o voucher escrito en prefijo público de R2.
- Worker sin bloque `try/finally` liberando buffers de OpenCV.
