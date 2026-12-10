# OLIMPO-INGESTA-V2 · Integraciones Omnicanal (`v2/integrations/`)

Este directorio provee conectores desacoplados Zero-Trust sin exponer credenciales reales:

1. **Workflow n8n (`n8n/whatsapp_intake_workflow.json`):**
   - Importable directamente en n8n.
   - Ejecuta `POST /api/v2/intake/whatsapp/prefilter` **antes** de descargar cualquier imagen o documento desde WhatsApp Cloud API.
   - Si el API responde `403 UNREGISTERED_SENDER`, envía un mensaje breve invitando a iniciar sesión con Google y vinculación, terminando el flujo con `0` bytes descargados y `0` tokens de Gemini.
   - Si el emisor está vinculado, realiza el ciclo asíncrono completo (`Download Media -> presign -> PUT R2 -> commit 202 con Idempotency-Key=wa-<wamid> -> polling -> notificación WhatsApp`).

2. **Adaptador Receptor `Opti[NN]` (`opti_adapter/`):**
   - Router FastAPI reutilizable (`create_opti_receiver_router`) para conectar cualquier vertical (`OptiAbarrotes`, `OptiClean`, `OptiGastro`, `OptiSalud`, `OptiModa`, `OptiTech`, `OptiHuevos`, `OptiZapatos`, `OptiBelleza`) con verificación HMAC-SHA256 en tiempo constante (`hmac.compare_digest`), validación contra `schemas/v2/OlimpoProvisionEnvelope.v2.schema.json` e idempotencia por `X-Idempotency-Key`.

## Variables de Entorno Necesarias (n8n y Adaptador Opti[NN])
- `OLIMPO_API_BASE_URL`: URL HTTPS del API Gateway v2 (sin `/` final).
- `WHATSAPP_PHONE_NUMBER_ID`: ID del número de WhatsApp Business Cloud API.
- Credencial n8n `Olimpo API Bearer Auth`: header `Authorization: Bearer <token-rol-CANAL_REMOTO_VERIFICADO>`.
- Credencial n8n `WhatsApp Cloud Bearer Auth`: header `Authorization: Bearer <token-meta>`.
- `OLIMPO_ENVELOPE_HMAC_SECRET`: secreto compartido para verificar `X-Olimpo-Signature: sha256=...` en el receptor `Opti[NN]`.
