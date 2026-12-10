# Skill: Omnichannel WhatsApp/n8n & Opti[NN] Webhook Guard

## Alcance
Aplicable a `v2/integrations/**` y cualquier conector remoto de ingesta o despacho.

## Reglas No Negociables
1. **Pre-filtro Zero-Trust antes de descargar medios:** Todo mensaje entrante de WhatsApp debe validarse primero contra `POST /api/v2/intake/whatsapp/prefilter`. Si el emisor no está vinculado y `ACTIVE` en `users_auth.linked_whatsapp`, responder un mensaje breve de registro Google y detener la ejecución inmediatamente.
2. **Idempotencia por mensaje:** Usar `wa-{wamid}` como `Idempotency-Key` en `POST /api/v2/intake/commit` para evitar ingestas duplicadas ante reintentos del webhook de WhatsApp.
3. **Verificación HMAC en tiempo constante:** Todo receptor de `OlimpoProvisionEnvelope v2.0` en los SaaS `Opti[NN]` debe validar `X-Olimpo-Signature: sha256=<hex>` sobre el cuerpo crudo usando `hmac.compare_digest` antes de parsear o mutar datos del tenant.
4. **Cero secretos en plantillas:** Los workflows `.json` de n8n deben usar exclusivamente referencias a variables/credenciales de n8n (`{{$env.OLIMPO_API_BASE_URL}}`, credenciales nombradas), jamás tokens ni claves literales.

## Criterio de Rechazo
- Workflow n8n que descarga imágenes de números desconocidos, omite `Idempotency-Key` o contiene URLs/tokens privados hardcodeados.
