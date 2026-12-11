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

## ADR-009 · Propiedad de Comerciante y Vouchers Privados bajo URL Firmada Temporal
- **Decisión:** Vincular `merchants_master.owner_user_id` con `users_auth.id` y exponer comprobantes Yape/Plin en el CMS únicamente vía `presigned PUT/GET` (`<= 300 s`) sobre el prefijo privado `vouchers/*`.
- **Motivo:** Garantizar aislamiento estricto entre comercios titulares y evitar exposición pública de comprobantes bancarios.

## ADR-010 · Exportación Estática en `v2/web` sin Secretos ni Proxy de Binarios
- **Decisión:** Configurar `v2/web` con `output: "export"`, `trailingSlash: true` y `_redirects` (`/c/* -> /c/_/index.html 200`), subiendo medios directo a R2 vía `XMLHttpRequest` con progreso y usando `object-contain` para preservar la nitidez nativa de los SKUs.
- **Motivo:** Mantener hosting gratuito global en Cloudflare Pages con 0 carga binaria en el API Gateway.

## ADR-011 · Pre-Filtro WhatsApp en n8n y Adaptador Receptor HMAC para `Opti[NN]`
- **Decisión:** Obligar al flujo n8n a validar `linked_whatsapp` antes de descargar medios (`wa-{wamid}` como `Idempotency-Key`) y ofrecer un router FastAPI reutilizable en `v2/integrations/opti_adapter/` con `hmac.compare_digest` y validación de contrato `2.0.0`.
- **Motivo:** Evitar consumo de IA desde emisores anónimos y acelerar el onboarding de verticales existentes.

## ADR-012 · Fail-Fast CORS en Producción, TLS Redis en Celery y Alta Idempotente de `SUPER_ADMIN`
- **Decisión:** Prohibir `ALLOWED_ORIGINS=*` (o HTTP no cifrado) cuando `APP_ENV=production` fallando al arranque, configurar SSL automático en Celery para URLs `rediss://`, y pre-registrar administradores vía `bootstrap_admin.py` con marcador `pending-google-sub:<email>` que se vincula al `sub` real en el primer login OAuth con `email_verified == true`.
- **Motivo:** Prevenir configuraciones inseguras en producción, compatibilizar colas con Redis administrado con TLS y permitir bootstrap operativo antes de capturar el `sub` de Google del administrador.

## ADR-013 · Ruta 1 Sin Costo (Render Free + HF Private Space 16 GB + Upstash Redis)
- **Decisión:** Desplegar el piloto 24/7 combinando Render Free (API Gateway vía `v2/deploy/render/render.v2.yaml`), Hugging Face Private Docker Space (`v2/deploy/hf/` con servidor HTTP `/health` en `:7860`, Celery Worker + Beat y 16 GB RAM para OpenCV), Upstash Redis TLS (`worker_enable_remote_control=False`, `--without-gossip --without-mingle --without-heartbeat`, `visibility_timeout=10800`), Supabase (tablas v2 aisladas sin colisión frente a `card_ingestions` v1.0) y Cloudflare R2/Pages.
- **Motivo:** Operar v2.0 end-to-end 100% en la nube con costo `$0` manteniendo holgura de memoria para OpenCV y preservando la cuota diaria de comandos en Upstash Free.


