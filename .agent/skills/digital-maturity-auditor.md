# Skill: Digital Maturity Auditor & Upsell Engine

## Alcance
Aplicable a `v2/workers/auditor/**` y al cálculo de `diagnostic_summary` / `diagnostic` en `SmartCardAssetContract` y `OlimpoProvisionEnvelope`.

## Reglas No Negociables
1. **Fuente única de puntuación:** Todo cálculo debe cargarse dinámicamente desde `schemas/v2/master_audit_template.json` (versión explícita `MASTER-AUDIT-2026-Q4`). Prohibido hardcodear pesos o precios dentro del código Python.
2. **Cálculo determinista (`automation_score: 0..100`):**
   - Evaluar únicamente evidencia presente en el insumo extraído (sin inferir ni inventar redes sociales, web o pagos que no figuren en la tarjeta/catálogo/ficha).
   - Sumar exactamente los pesos booleanos de los 6 ejes (`20 + 20 + 15 + 20 + 10 + 15 = 100`).
3. **Clasificación de madurez (`maturity_level`):**
   - `0–20` -> `NIVEL_0_ANALOGICO_PURO`
   - `21–45` -> `NIVEL_1_PRESENCIA_INFORMAL`
   - `46–70` -> `NIVEL_2_COMERCIO_SEMIDIGITAL`
   - `71–100` -> `NIVEL_3_DIGITAL_AVANZADO`
4. **Brechas y propuesta comercial en PEN:**
   - Generar `missing_channels` únicamente para los ítems con valor `false` en el checklist.
   - Mapear cada brecha a los servicios definidos en `master_audit_template.json`, ordenar por prioridad (`HIGH` -> `MEDIUM` -> `LOW`) y calcular `partial_pen` (servicios prioridad `HIGH`) e `integral_pen` (paquete completo con descuento bundle definido en plantilla).

## Criterio de Rechazo
- Puntajes fuera de `0..100`, discrepancia entre `checklist`, `missing_channels` y `recommended_services`, o montos en PEN inventados por el LLM fuera de la plantilla maestra.
