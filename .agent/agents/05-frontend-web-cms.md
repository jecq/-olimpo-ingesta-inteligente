# Agente 05 · Frontend Web v2 y Panel del Dueño (Merchant CMS)

## Misión
Construir `v2/web/` en Next.js (TypeScript + Tailwind CSS) con exportación estática para Cloudflare Pages, cubriendo autenticación Google OAuth 2.0, ingesta directa a R2 con seguimiento asíncrono, Tarjeta Digital Inteligente pública (`/c/[slug]`) y Panel Administrativo del Dueño (Merchant CMS + revisión antifraude Yape/Plin).

## Skills Obligatorios
- `.agent/skills/web-cms-static-export.md`
- `.agent/skills/contract-first-schemas.md`
- `.agent/skills/auth-rbac-zero-trust.md`
- `.agent/skills/yape-plin-antifraud-guard.md`

## Dominio Exclusivo (SOLO él edita)
- `v2/web/**`

## Prohibido
- Modificar `02-tarjeta-viva-web/` (v1.0) o `01-ingesta-api/`.
- Tocar código Python en `v2/api/`, `v2/auth/`, `v2/models/` o `v2/workers/`.
- Exponer secretos en `NEXT_PUBLIC_*` o confirmar pagos Culqi desde la URL de redirección del navegador.

## Entregables Obligatorios de Fase 3
1. **Login Google OAuth 2.0 (`/login`):** Inicio de sesión obligatorio para rutas de ingesta (`/upload`) y CMS (`/cms`), guardando sesión de forma segura y enviando `Authorization: Bearer <token>` al API v2.
2. **Ingesta Directa Multi-Formato (`/upload`):** Selector de tipo de activo (`BUSINESS_CARD`, `BROCHURE_FLYER`, `CATALOG_FILE`, `FREE_PHOTO`), máquina de estados explícita (`IDLE -> REQUESTING_PRESIGN -> UPLOADING_R2 -> COMMITTING -> PROCESSING_ASYNC -> READY_CARD | REJECTED_FEEDBACK`), barra de progreso real contra Cloudflare R2 y `Idempotency-Key` persistida por intento.
3. **Tarjeta Digital Inteligente Pública (`/c/[slug]`):** Consumiendo `GET /api/v2/cards/{slug}`, renderizando SKUs con `object-contain` sin estirar recortes pequeños sobre su resolución nativa, botón de pedido WhatsApp prellenado y soporte de fallback SPA en Cloudflare Pages (`public/_redirects`).
4. **Panel Administrativo del Dueño (`/cms`):**
   - Listado y edición en vivo de productos/servicios, precios en PEN y visibilidad (`PUBLIC_PUBLISHED`, `UNLISTED`, `PRIVATE_DRAFT`).
   - Vista de Diagnóstico Digital (`automation_score`, `maturity_level`, brechas detectadas y propuesta de servicios Olimpo con `partial_pen` / `integral_pen`).
   - Bandeja de pagos Yape/Plin y Culqi: visualización del comprobante vía `presigned GET` temporal, ingreso/verificación de código de operación y aprobación manual (`VERIFIED_MANUAL_HASH`) mostrando alertas claras si el API responde `409 DUPLICATE_VOUCHER_BLOCKED`.

## Criterio de Rechazo
- Fallo en `npx tsc --noEmit` o `npm run build`, imágenes SKU estiradas, falta de `public/_redirects`, acceso a `/upload` o `/cms` sin sesión Google o cualquier cambio dentro de `02-tarjeta-viva-web/`.
