# Despliegue de OLIMPO-INGESTA-V2 en VPS con Coolify

Este directorio contiene `docker-compose.coolify.yml` para ejecutar `01-olimpo-ingesta-v2` 24/7 en Coolify (`api-v2`, `worker`, `beat` + `redis` interno con `noeviction`), manteniendo Supabase PostgreSQL, Cloudflare R2 y Cloudflare Pages.

## Parámetros en Coolify
- **Repositorio:** `https://github.com/jecq/-olimpo-ingesta-inteligente.git`
- **Rama:** `v2-ecosystem`
- **Build Pack:** `Docker Compose`
- **Docker Compose Location:** `v2/deploy/vps/docker-compose.coolify.yml`
- **Dominio del servicio `api-v2`:** `https://api-v2.olimpoenterprise.space:8000`

## Variables requeridas en Coolify (Environment Variables)
Copiar desde `v2/.env` (sin comillas ni espacios extra) y añadir:
- `REDIS_PASSWORD`: contraseña aleatoria fuerte solo para el Redis interno de este stack.
- `RUN_MIGRATIONS_ON_START`: `false` (o `true` solo si hay nuevas migraciones Alembic pendientes).
- `WEB_CONCURRENCY`: `2`
- `CELERY_CONCURRENCY`: `2`

## Corte de DNS y verificación
1. Verificar que `api-v2` quede `Healthy` en Coolify.
2. En Cloudflare DNS, apuntar `api-v2.olimpoenterprise.space` hacia la IPv4 del VPS (`144.217.91.37`).
3. Ejecutar desde la raíz del repo:
   ```bash
   python v2/scripts/smoke_prod.py --api-url https://api-v2.olimpoenterprise.space --web-url https://tarjeta.olimpoenterprise.space
   ```
4. Si usas webhook de Culqi en producción, confirmar la URL `https://api-v2.olimpoenterprise.space/api/v2/payments/culqi/webhook`.
