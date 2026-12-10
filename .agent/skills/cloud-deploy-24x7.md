# Skill: Cloud Deploy 24x7 & Hardening (Railway + Cloudflare R2/Pages + Supabase)

## Alcance
Aplicable a `v2/api/Dockerfile`, `v2/worker/Dockerfile`, `v2/deploy/**`, `v2/scripts/**`, `v2/config.py`, `v2/main.py` y `v2/celery_app.py`.

## Reglas No Negociables
1. **Contenedores sin root y puerto dinámico Railway:**
   - Todos los Dockerfiles productivos deben ejecutar procesos con usuario no-root (`USER appuser`).
   - El API Gateway debe enlazar dinámicamente a `${PORT:-8000}` (`--host 0.0.0.0 --port "${PORT:-8000}"`) respetando `--proxy-headers` detrás de Railway Edge.
   - Los scripts `.sh` deben preservar fin de línea LF (`\n`) y los Dockerfiles deben normalizar (`sed -i 's/\r$//'`) y asignar permisos `+x` antes de bajar privilegios a `appuser`.
2. **Soporte TLS (`redis://` y `rediss://`) en Celery:**
   - Todo worker y scheduler (`beat`) debe aceptar URLs `rediss://` configurando `broker_use_ssl` y `redis_backend_use_ssl` vía `REDIS_TLS_CERT_REQS` (`CERT_REQUIRED` por defecto).
   - `celery beat` bajo usuario no-root debe escribir su archivo schedule en `/tmp/celerybeat-schedule` para no fallar por permisos en `/app`.
3. **Prohibición estricta de `ALLOWED_ORIGINS=*` en producción:**
   - Cuando `APP_ENV=production`, `v2/main.py` debe fallar al iniciar (`ValueError`) si `ALLOWED_ORIGINS` está vacío, contiene `*` o incluye orígenes sin `https://`.
4. **Política CORS obligatoria en bucket privado R2 (`olimpo-v2-private`):**
   - Permitir únicamente `PUT`, `GET`, `HEAD` desde los orígenes HTTPS productivos (`https://tarjeta.olimpoenterprise.space`), con `AllowedHeaders: ["*"]` y `ExposeHeaders: ["ETag"]` para subidas directas desde navegador (`presign -> PUT -> commit`).
5. **Alta operativa idempotente y verificación post-despliegue:**
   - Registrar el primer `SUPER_ADMIN` y sembrar los verticales mediante `v2/scripts/bootstrap_admin.py` (idempotente; en el primer login Google verificado vincula automáticamente su `google_sub` real si fue creado como `pending-google-sub:<email>`).
   - Todo despliegue a producción debe validarse con `v2/scripts/smoke_prod.py --api-url <URL_API> --web-url <URL_WEB>` antes de declarar operación 24/7.

## Criterio de Rechazo
- Contenedor ejecutándose como `root`, puerto `8000` hardcodeado ignorando `$PORT`, `ALLOWED_ORIGINS=*` aceptado en producción, bucket privado R2 sin `ExposeHeaders: ["ETag"]`, secretos literales en manifiestos/runbook o despliegue sin `smoke_prod.py` en `PASS`.
