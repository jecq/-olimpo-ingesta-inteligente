# OLIMPO-INGESTA-V2 · Runbook de Despliegue 24/7 (Railway + Cloudflare R2/Pages + Supabase)

Guía operativa para desplegar `v2/` desde la rama `v2-ecosystem` **sin afectar la v1.0** (`01-ingesta-api/`, `02-tarjeta-viva-web/`).  
**Importante:** Ningún archivo de este repositorio debe contener secretos reales; todas las claves se cargan exclusivamente en los paneles de Railway, Cloudflare Pages y Supabase.

---

## 1. Orden Obligatorio de Activación

1. **Supabase (PostgreSQL + PostGIS):**
   - Abre **SQL Editor** en tu proyecto Supabase y ejecuta [`00_enable_postgis.sql`](./supabase/00_enable_postgis.sql) para habilitar `postgis`.
   - Obtén la cadena **Session Pooler (IPv4, puerto 5432)** con formato `postgresql+psycopg://<USER>:<PASSWORD>@<POOLER_HOST>:5432/postgres?sslmode=require`.
   - Ejecuta migraciones de `v2/` apuntando a esa URI:
     ```sh
     cd v2
     DATABASE_URL="<TU_SESSION_POOLER_URI>" alembic upgrade head
     ```
   - Registra tu primer `SUPER_ADMIN` y verifica los 9 `Opti[NN]` + `PENDING_LABS` (idempotente):
     ```sh
     DATABASE_URL="<TU_SESSION_POOLER_URI>" python -m v2.scripts.bootstrap_admin \
       --email "<TU_CORREO_GOOGLE>" \
       --whatsapp "+519XXXXXXXX"
     ```
     *(Si omites `--google-sub`, el sistema creará un marcador `pending-google-sub:<email>` y enlazará automáticamente el `sub` real en tu primer login Google con `email_verified=true`.)*

2. **Cloudflare R2 (Partición Privado vs. Público):**
   - **Bucket privado (`olimpo-v2-private`, sin acceso público):**
     - Pega [`cors_private_bucket.json`](./r2/cors_private_bucket.json) en **Settings → CORS Policy**.
     - Verifica que incluya `PUT`, `GET`, `HEAD`, `AllowedHeaders: ["*"]` y `ExposeHeaders: ["ETag"]` para `https://tarjeta.olimpoenterprise.space`.
     - *(Solo en entornos de prueba/staging local puedes añadir temporalmente `"http://localhost:3000"` en `AllowedOrigins`, nunca en producción cerrada).*
   - **Bucket público (`olimpo-v2-public`):**
     - Enlaza el dominio personalizado CDN `media.olimpoenterprise.space` (solo lectura pública para `cards/*`, `crops/*`, `public-assets/*`).

3. **Redis (Railway Redis o Upstash TLS):**
   - Si tu proveedor entrega `redis://...` usa `REDIS_TLS_CERT_REQS=CERT_REQUIRED` (inactivo cuando no es TLS).
   - Si entrega `rediss://...`, Celery activa automáticamente `broker_use_ssl` y `redis_backend_use_ssl` respetando `REDIS_TLS_CERT_REQS` (`CERT_REQUIRED` recomendado; usa `CERT_NONE` solo si el proveedor utiliza certificado autofirmado).

4. **Railway (3 servicios desde la raíz del repo, rama `v2-ecosystem`):**
   - **`olimpo-v2-api`**: Configura `RAILWAY_CONFIG_FILE=v2/deploy/railway/railway.api.json` (o usa `v2/api/Dockerfile` y healthcheck `/health`). Railway inyecta `$PORT` dinámicamente y `start_api.sh` escucha en `0.0.0.0:$PORT`.
   - **`olimpo-v2-worker`**: Configura `RAILWAY_CONFIG_FILE=v2/deploy/railway/railway.worker.json` y asigna **1024–2048 MB de RAM** para OpenCV/superres (`CELERY_CONCURRENCY=2`, `--max-tasks-per-child=50`).
   - **`olimpo-v2-beat`**: Configura `RAILWAY_CONFIG_FILE=v2/deploy/railway/railway.beat.json` (`WORKER_MODE=beat`, replica única = `1`) para despachar tareas diferidas `q_labs_deferred` (3600–7200 s).

5. **Cloudflare Pages (`v2/web`):**
   - Proyecto nuevo conectado a `jecq/-olimpo-ingesta-inteligente`, rama `v2-ecosystem`:
     - **Root directory:** `v2/web`
     - **Build command:** `npm ci && npm run build`
     - **Build output directory:** `out`
   - Asocia el dominio personalizado `https://tarjeta.olimpoenterprise.space`.
   - En **Google Cloud Console → OAuth 2.0 Client ID**, agrega `https://tarjeta.olimpoenterprise.space` en *Authorized JavaScript origins*.

---

## 2. Matriz de Variables de Entorno por Servicio (Sin Secretos)

### A. Railway: `olimpo-v2-api`
| Variable | Valor / Formato | Requerida |
| :--- | :--- | :--- |
| `APP_ENV` | `production` | Sí |
| `GEMINI_MODEL` | `gemini-2.5-flash-lite` | Sí |
| `ALLOW_DEMO_FALLBACK` | `false` | Sí |
| `DATABASE_URL` | URI Session Pooler Supabase (IPv4) | Sí |
| `REDIS_URL` | `redis://...` o `rediss://...` | Sí |
| `REDIS_TLS_CERT_REQS` | `CERT_REQUIRED` | Si usa `rediss://` |
| `GOOGLE_CLIENT_ID` | Client ID web de Google OAuth 2.0 | Sí |
| `GOOGLE_JWKS_URL` | `https://www.googleapis.com/oauth2/v3/certs` | Sí |
| `R2_ACCOUNT_ID` | ID de cuenta Cloudflare | Sí |
| `R2_ACCESS_KEY_ID` | Clave S3 de R2 | Sí |
| `R2_SECRET_ACCESS_KEY` | Secreto S3 de R2 | Sí |
| `R2_ENDPOINT_URL` | `https://<ACCOUNT_ID>.r2.cloudflarestorage.com` | Sí |
| `R2_BUCKET_PRIVATE` | `olimpo-v2-private` | Sí |
| `R2_BUCKET_PUBLIC` | `olimpo-v2-public` | Sí |
| `R2_PUBLIC_DOMAIN` | `media.olimpoenterprise.space` | Sí |
| `ALLOWED_ORIGINS` | `https://tarjeta.olimpoenterprise.space` (jamás `*`) | Sí |
| `SMART_CARD_PUBLIC_BASE_URL` | `https://tarjeta.olimpoenterprise.space` | Sí |
| `CULQI_WEBHOOK_SECRET` | Secreto HMAC de Culqi | Sí |
| `OLIMPO_ENVELOPE_HMAC_SECRET` | Secreto HMAC-SHA256 hacia `Opti[NN]` | Sí |
| `RUN_MIGRATIONS_ON_START` | `false` (o `true` solo si prefieres migrar en arranque) | Opcional |
| `WEB_CONCURRENCY` | `1` (o `2` según plan Railway) | Opcional |

### B. Railway: `olimpo-v2-worker` y `olimpo-v2-beat`
- Comparten `APP_ENV`, `GEMINI_MODEL=gemini-2.5-flash-lite`, `GEMINI_API_KEY`, `ALLOW_DEMO_FALLBACK=false`, `DATABASE_URL`, `REDIS_URL`, `REDIS_TLS_CERT_REQS`, credenciales/buckets `R2_*`, `SMART_CARD_PUBLIC_BASE_URL` y `OLIMPO_ENVELOPE_HMAC_SECRET`.
- Específicas de Worker: `WORKER_MODE=worker`, `CELERY_CONCURRENCY=2`, `CELERY_QUEUES=q_intake_realtime,q_labs_deferred,q_dead_letter`.
- Específicas de Beat: `WORKER_MODE=beat` (mantener exactamente 1 réplica activa).

### C. Cloudflare Pages: `v2/web`
| Variable | Valor / Formato |
| :--- | :--- |
| `NEXT_PUBLIC_API_BASE_URL` | `https://<TU-API-V2>.up.railway.app` (sin `/` final) |
| `NEXT_PUBLIC_GOOGLE_CLIENT_ID` | Mismo `GOOGLE_CLIENT_ID` que `olimpo-v2-api` |
| `NEXT_PUBLIC_APP_NAME` | `Olimpo Tarjeta Inteligente v2` |

---

## 3. Verificación Post-Despliegue (`smoke_prod.py`)

Una vez desplegados Railway y Cloudflare Pages, ejecuta desde tu máquina o CI:

```sh
python -m v2.scripts.smoke_prod \
  --api-url https://<TU-API-V2>.up.railway.app \
  --web-url https://tarjeta.olimpoenterprise.space
```

Todas las 7 pruebas (`api_health`, `api_presign_unauthorized`, `api_cors_preflight`, `api_card_not_found`, `web_login_route`, `web_upload_route`, `web_cms_route`) deben terminar en `[PASS]` con código de salida `0`.
