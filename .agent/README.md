# OLIMPO-INGESTA-V2 · Gobierno de Agentes y Contratos

Este directorio define **quién** puede modificar **qué** carpetas y **bajo qué reglas técnicas** dentro de `OLIMPO-INGESTA-V2`.

## Reglas No Negociables
1. **Propiedad exclusiva:** Cada agente modifica únicamente los archivos declarados en su dominio (`.agent/agents/*.md`).
2. **Aislamiento de v1.0:** Los servicios productivos actuales (`01-ingesta-api/` y `02-tarjeta-viva-web/`) no se modifican ni interrumpen. Todo desarrollo v2 vive en `v2/`, `schemas/v2/` y `docs/v2/` dentro de la rama `v2-ecosystem`.
3. **Contratos antes que código:** Los esquemas en `schemas/v2/` en la raíz del repositorio son la única fuente de verdad contractual entre backend, workers, web, Flutter y `Opti[NN]`.
4. **Compuerta de evidencia:** Ningún agente declara "terminado" sin que `09-qa-carga-devops` ejecute y apruebe `qa-evidence-gate.md` con salidas reales.

## Activación de Fase 1
- **Agentes activos:** `01`, `02`, `03`, `09`
- **Skills obligatorios:** Los 7 archivos en `.agent/skills/`
- **Schemas vigentes:** Los 3 archivos en `schemas/v2/`
