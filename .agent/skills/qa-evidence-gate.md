# Skill: QA Evidence Gate

## Alcance
Compuerta obligatoria antes de declarar completado cualquier ticket, fase o hotfix de `OLIMPO-INGESTA-V2`.

## Reglas No Negociables
1. **Cero afirmaciones sin evidencia:** Prohibido declarar "listo" o "verificado" sin adjuntar la salida real de los comandos ejecutados tras el último cambio de código.
2. **Umbrales mínimos obligatorios en Fase 1:**
   - Tests completos: `pytest v2/tests -v` (100% PASS).
   - Seguridad RBAC: `pytest v2/tests/security -v` (`401` sin token, `403` rol inválido, `200/202` rol válido).
   - Idempotencia y E2E: `pytest v2/tests/e2e_intake -v` (100% PASS).
   - Anti-fraude pagos: `pytest v2/tests/antifraud -v` (hash duplicado bloqueado + Culqi HMAC).
   - Concurrencia: `pytest v2/tests/concurrency -v` (50 envíos simultáneos, 0 deadlocks, latencia p95 `< 150 ms`).
   - Migraciones: `alembic upgrade head && alembic downgrade -1 && alembic upgrade head`.
   - Calidad y contenedores: `ruff check v2/` (0 errores) y `docker compose -f v2/docker-compose.yml config` (PASS).
3. **Reporte obligatorio:** Adjuntar tabla con Comando, Resultado (`PASS`/`FAIL`), Duración y extracto real de salida.

## Criterio de Rechazo
- Cualquier prueba crítica en `FAIL`, omisión de medición de latencia en `commit` o ausencia de evidencia textual.
