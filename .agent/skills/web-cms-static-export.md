# Skill: Web v2 & Merchant CMS (Cloudflare Pages Static Export)

## Alcance
Aplicable a todo el frontend en `v2/web/**`.

## Reglas No Negociables
1. **Exportación estática obligatoria:** `next.config.ts` debe fijar `output: "export"`, `trailingSlash: true` y `images: { unoptimized: true }`, con `wrangler.toml` apuntando a `out` y `public/_redirects` resolviendo `/c/* /c/_/index.html 200` y `/cms/* /cms/index.html 200` para navegación directa desde WhatsApp y CDN global.
2. **URL de API única y cero secretos en cliente:** Toda llamada apunta únicamente a `NEXT_PUBLIC_API_BASE_URL` (sin `/` final). Jamás incluir claves privadas, `CULQI_WEBHOOK_SECRET`, `R2_SECRET_ACCESS_KEY` ni `GEMINI_API_KEY` en `v2/web/`.
3. **Fidelidad visual en Tarjeta Inteligente:** Los recortes SKU de la Mini-Tienda se renderizan centrados con `object-contain h-auto w-auto max-h-full max-w-full` para impedir estiramiento borroso por encima de su resolución nativa; si un ítem tiene `image_url: null` (servicio sin foto), mostrar tarjeta limpia de servicio sin icono roto.
4. **Máquina de estados de ingesta asíncrona:** Jamás enviar archivos binarios al API FastAPI. Siempre ejecutar `presign -> PUT directo a R2 -> commit (202 + Idempotency-Key) -> polling a GET /api/v2/intake/jobs/{job_id}` con manejo explícito de `REJECTED_OUT_OF_SCOPE`, `REJECTED_UNREADABLE` y reintento seguro.
5. **Seguridad en CMS y Pagos:** Nunca mostrar ni guardar `raw_source_ref`. Los vouchers Yape/Plin se cargan únicamente mediante la URL temporal devuelta por el backend y toda aprobación requiere confirmación explícita del titular.

## Criterio de Rechazo
- Build no estático (`next start` requerido), estiramiento de recortes pequeños, envío multipart al API v2 o errores de TypeScript (`npx tsc --noEmit`).
