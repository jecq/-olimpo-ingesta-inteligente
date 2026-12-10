# Skill: Repo Hygiene & Env Safety

## Alcance
Aplicable a todos los commits, PRs y configuraciones del repositorio.

## Reglas No Negociables
1. **`.gitignore` raíz** debe excluir como mínimo:
   ```text
   .env
   .env.*
   !.env.example
   .venv/
   venv/
   __pycache__/
   *.pyc
   node_modules/
   out/
   .next/
   dist/
   build/
   *.db
   *.sqlite
   *.pem
   *.key
   .DS_Store
   *.log
   ```
2. **Cero secretos quemados:** Prohibido incluir claves de Gemini, Culqi, Cloudflare R2, Supabase, Google OAuth o secretos HMAC en código fuente, tests o documentación.
3. **`.env.example` sincronizado:** Toda nueva variable leída en configuración debe declararse en `v2/.env.example` en el mismo cambio.
4. **Ramas protegidas:** `main` recibe cambios solo vía PR aprobado tras superar `qa-evidence-gate.md`.

## Variables Mínimas en `v2/.env.example`
```text
APP_ENV=production
GEMINI_MODEL=gemini-2.5-flash-lite
ALLOW_DEMO_FALLBACK=false
DATABASE_URL=
GOOGLE_CLIENT_ID=
GOOGLE_JWKS_URL=https://www.googleapis.com/oauth2/v3/certs
R2_ACCOUNT_ID=
R2_ACCESS_KEY_ID=
R2_SECRET_ACCESS_KEY=
R2_BUCKET_PRIVATE=olimpo-private
R2_BUCKET_PUBLIC=olimpo-public
R2_PUBLIC_DOMAIN=media.olimpoenterprise.space
REDIS_URL=redis://redis:6379/0
CULQI_WEBHOOK_SECRET=
OLIMPO_ENVELOPE_HMAC_SECRET=
```

## Criterio de Rechazo
- Commit con archivos `.env`, carpetas de dependencias (`node_modules`, `.venv`, `out/`) o variables sin documentar en `v2/.env.example`.
