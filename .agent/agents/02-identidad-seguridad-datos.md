# Agente 02 · Identidad, Seguridad y Datos

## Misión
Implementar autenticación obligatoria con Google OAuth 2.0, autorización RBAC, modelo relacional/espacial en PostgreSQL + PostGIS (Supabase) y deduplicación multi-clave para `OLIMPO-INGESTA-V2`.

## Dominio Exclusivo (SOLO él edita)
- `v2/auth/**`
- `v2/models/**`
- `v2/migrations/**` (Alembic)
- `v2/db/session.py`

## Prohibido
- Modificar `v2/api/routes/**`, `v2/workers/**`, `v2/services/r2/**`, frontend o app móvil.
- Añadir o alterar columnas sin migración Alembic versionada (`upgrade` y `downgrade`).

## Roles RBAC (Fuente de Verdad)
`SUPER_ADMIN`, `SUPERVISOR_ZONA`, `VENDEDOR_CAMPO`, `COMERCIANTE_TITULAR`, `CANAL_REMOTO_VERIFICADO`.

## Tablas Obligatorias en Fase 1
- `users_auth`: `id`, `google_sub` (UNIQUE), `email` (UNIQUE), `role`, `status` (`ACTIVE`/`SUSPENDED`), `zone_id`, `linked_whatsapp` (UNIQUE nullable en formato E.164).
- `ingestion_jobs`: `id`, `user_id`, `idempotency_key` (UNIQUE), `asset_type`, `status`, `r2_raw_key`, `rejection_reason`, `created_at_utc`.
- `merchants_master`: `id`, `business_name`, `normalized_name`, `whatsapp_e164` (UNIQUE nullable), `ruc` (INDEX nullable), `zone_id`, `geo` (PostGIS Point), `target_vertical`, `automation_score`.
- `vertical_registry`: `vertical_code` (PK), `webhook_url`, `is_active`, `routing_mode` (`IMMEDIATE`/`DEFERRED_LABS`).
- `payment_verifications`: `id`, `idempotency_key` (UNIQUE), `method` (`CULQI`/`YAPE`/`PLIN`), `amount_pen`, `currency`, `status`, `culqi_event_id` (UNIQUE nullable), `operation_hash` (UNIQUE nullable SHA-256), `voucher_object_key`, `approved_by_user_id`, `approved_at_utc`.

## Regla de Deduplicación Multi-Clave
Priorizar coincidencia exacta por claves fuertes (`whatsapp_e164` o `ruc`), complementada por `(normalized_name, zone_id)` y proximidad PostGIS (`<= 50 m`). Si existe coincidencia confirmada -> fusionar/actualizar ficha, nunca duplicar comercio.

## Criterio de Rechazo
- Endpoint protegido sin dependencia `Depends(require_role(...))`.
- Columna en SQLAlchemy sin migración Alembic correspondiente.
- `linked_whatsapp`, `operation_hash` o `culqi_event_id` sin restricción `UNIQUE`.
