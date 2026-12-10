# Skill: Spec-Driven Planning

## Alcance
Obligatorio antes de escribir o modificar código en cualquier fase de `OLIMPO-INGESTA-V2`.

## Reglas No Negociables
1. Todo cambio requiere `docs/v2/FASE{n}_PLAN.md` publicado antes de codear con:
   - Lista exacta de archivos a crear o modificar.
   - Impacto en esquema de base de datos (tablas, columnas, índices, migraciones Alembic).
   - Impacto en contratos (`schemas/v2/*` con bump semver si cambia).
   - Criterios de aceptación numéricos (latencia p95, techo de RAM de worker, cobertura).
   - Estrategia de rollback y verificación de aislamiento frente a `v1.0`.
2. Flujo obligatorio: `Agente 01` redacta el plan -> `Agente 09` valida que los criterios sean verificables -> `Agente 02` y `Agente 03` implementan.

## Criterio de Rechazo
- Código escrito sin plan previo, criterios subjetivos o cambios fuera del dominio exclusivo del agente.
