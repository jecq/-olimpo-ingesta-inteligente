# Skill: Async Worker Resilience

## Alcance
Aplicable al API Gateway FastAPI, servicio R2 y workers Redis/Celery.

## Reglas No Negociables
1. **Subida directa a R2 privado (`raw/*`):** `POST /api/v2/intake/presign` valida MIME y tamaño máximo (15 MB imágenes / 25 MB catálogos PDF/Excel) antes de firmar URL `PUT` con TTL `<= 300 s`.
2. **Commit no bloqueante (`202 Accepted`):** `POST /api/v2/intake/commit` exige header `Idempotency-Key`, valida existencia del objeto en R2, persiste estado `QUEUED` en PostgreSQL, publica en `q_intake_realtime` y responde `202 Accepted` con latencia p95 `< 150 ms`.
3. **Idempotencia estricta:** Mismo `Idempotency-Key` retorna el `job_id` existente sin duplicar registros ni tareas.
4. **Colas y reintentos:**
   - `q_intake_realtime`: `acks_late=True`, 3 reintentos con backoff exponencial (`2^n` s + jitter).
   - `q_labs_deferred`: programación diferida con `countdown` entre `3600` y `7200` segundos (1–2 h) hacia Olimpo Labs.
   - `q_dead_letter`: captura trabajos tras agotar reintentos con traza estructurada.
5. **Dimensionamiento y liberación de memoria:** Configurar `worker_max_tasks_per_child=50` y liberar buffers de OpenCV en bloque `finally` (`del img`, `gc.collect()`). Dimensionar workers de visión en `1024 MB–2048 MB` en producción (reservando `512 MB` solo como perfil mínimo de test local).

## Criterio de Rechazo
- Procesamiento síncrono de OpenCV/Gemini en el endpoint HTTP, ausencia de `Idempotency-Key` o workers sin liberación de memoria.
