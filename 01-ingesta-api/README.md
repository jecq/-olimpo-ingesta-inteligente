---
title: Olimpo Ingesta Inteligente API
emoji: 🏛️
colorFrom: indigo
colorTo: purple
sdk: docker
app_port: 7860
pinned: false
---

# Olimpo Ingesta Inteligente API (`01-ingesta-api`)

Backend FastAPI + OpenCV (`opencv-contrib-python-headless` + SuperRes FSRCNN x2) + Google Gemini API (`google-genai`) del ecosistema **eOlimpo Enterprise**.

## Endpoints principales
- `GET /` y `GET /health` — Estado del servicio, base de datos y storage.
- `GET /docs` — Documentación interactiva Swagger/OpenAPI.
- `POST /api/v1/ingest/card` — Ingesta completa de tarjeta de negocio (EXIF + homografía + SuperRes + Gemini + recortes PNG + auditoría PEN).
- `GET /api/v1/cards` y `GET /api/v1/cards/{ingestion_id}` — Consulta de tarjetas procesadas.
- `POST /api/v1/provision/preview` — Contrato JSON webhook para el SaaS `Opti[NN]` correspondiente.

## Variables / Secrets recomendados en Hugging Face Spaces
- **Secrets:** `GEMINI_API_KEY`, `DATABASE_URL` (PostgreSQL/Supabase), `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` (o `SUPABASE_SERVICE_ROLE_KEY`).
- **Variables:** `GEMINI_MODEL=gemini-3.5-flash-lite`, `ALLOW_DEMO_FALLBACK=false`, `ALLOWED_ORIGINS=https://tu-proyecto.pages.dev`, `STORAGE_BACKEND=r2` (o `supabase` / `local`), `R2_ACCOUNT_ID`, `R2_BUCKET_NAME`, `R2_PUBLIC_BASE_URL`, `ENABLE_SUPERRES=true`.
