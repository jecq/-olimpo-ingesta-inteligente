# Skill: Auth & RBAC Zero-Trust

## Alcance
Aplicable a todos los endpoints HTTP, workers que consulten identidad y canales remotos (WhatsApp/n8n).

## Reglas No Negociables
1. **Cero acceso anónimo o gratuito:** Todo endpoint bajo `/api/v2/` (excepto `/health`) exige Google JWT válido y cuenta `ACTIVE`.
2. **Validación estricta de token Google:** Verificar firma contra Google JWKS (cacheado 1 h), `iss`, `aud` (`GOOGLE_CLIENT_ID`), `exp` y `email_verified == true`. Jamás confiar en `user_id` o `role` enviados en el cuerpo del request.
3. **RBAC por ruta y por propiedad de recurso:**
   - `POST /api/v2/intake/presign`: `VENDEDOR_CAMPO`, `SUPERVISOR_ZONA`, `CANAL_REMOTO_VERIFICADO`
   - `POST /api/v2/intake/commit`: `VENDEDOR_CAMPO`, `SUPERVISOR_ZONA`, `CANAL_REMOTO_VERIFICADO`
   - `GET /api/v2/intake/jobs/{job_id}`: propietario del job, `SUPERVISOR_ZONA` de la zona o `SUPER_ADMIN`
   - `POST /api/v2/payments/verify-manual`: `COMERCIANTE_TITULAR` (de su propio comercio) o `SUPER_ADMIN`
4. **Pre-filtro en canales remotos (WhatsApp/n8n):** Antes de descargar medios o encolar tareas, comprobar que el teléfono `E.164` exista en `users_auth.linked_whatsapp` con estado `ACTIVE`. Si no está vinculado, responder mensaje informativo breve invitando a registrarse con Google y cortar el flujo (`403 UNREGISTERED_SENDER`) sin consumir IA ni almacenamiento.
5. **Higiene de logs:** Prohibido registrar tokens Bearer, secretos HMAC o credenciales en logs o respuestas de error.

## Criterio de Rechazo
- Endpoint accesible sin Google JWT, bypass por variables de entorno de debug o procesamiento de WhatsApp sin vínculo verificado.
