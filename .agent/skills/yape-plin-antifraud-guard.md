# Skill: FinTech & Anti-Fraude de Pagos (Culqi Webhook + Yape/Plin Hash)

## Alcance
Aplicable a cualquier módulo de cobranzas, suscripciones de Olimpo Enterprise o pagos dentro de los verticales `Opti[NN]` y la Tarjeta Digital Inteligente.

## Reglas No Negociables
1. **Culqi Webhook como Fuente de Verdad Automática (`VERIFIED_AUTOMATIC`):**
   - Jamás marcar un pago de pasarela como `PAID` por redirección del navegador (`success_url`).
   - El estado `VERIFIED_AUTOMATIC` solo se activa al recibir y validar criptográficamente el webhook oficial de Culqi (`charge.succeeded` / orden pagada), verificando firma HMAC/secreto, `amount_pen`, `currency == "PEN"` e idempotencia por `culqi_event_id`.
2. **Yape y Plin mediante Revisión Manual Controlada + Hash Único (`PENDING_MANUAL_REVIEW` -> `VERIFIED_MANUAL_HASH`):**
   - Subir un comprobante Yape/Plin nunca marca el pago como pagado automáticamente; lo registra en `PENDING_MANUAL_REVIEW` con el voucher en R2 privado (`vouchers/*`).
   - **Bloqueo anti-reutilización:** Antes de registrar o aprobar una operación Yape/Plin, calcular `operation_hash = SHA256(normalized_provider + "|" + normalized_operation_code + "|" + exact_amount_pen + "|" + operation_minute_utc + "|" + receiver_identifier)`.
   - Si `operation_hash` ya existe en `payment_verifications`, rechazar de inmediato con `DUPLICATE_VOUCHER_BLOCKED` y registrar alerta de intento de fraude.
3. **Bitácora Inmutable:**
   - Toda aprobación manual (`VERIFIED_MANUAL_HASH`) exige rol autorizado (`COMERCIANTE_TITULAR` o `SUPER_ADMIN`) y guarda `approved_by_user_id`, `approved_at_utc`, `operation_hash` y referencia al voucher privado.

## Criterio de Rechazo
- Auto-aprobar capturas Yape/Plin sin hash único ni revisión autorizada, almacenar vouchers en bucket público de R2 o confirmar pagos Culqi desde el frontend.
