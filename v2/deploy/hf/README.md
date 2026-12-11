---
title: Olimpo Ingesta v2 Worker
emoji: ⚡
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
---

# Olimpo Ingesta Inteligente v2 · Worker + Beat (Hugging Face Private Space)

Contenedor de background **privado** (2 vCPU / 16 GB RAM Free) que ejecuta:
1. Servidor HTTP mínimo `/health` en puerto `7860` (`v2.deploy.hf.health_server`).
2. `celery beat` (`--schedule=/tmp/celerybeat-schedule`) para despachar `q_labs_deferred`.
3. `celery worker` (`--without-gossip --without-mingle --without-heartbeat`, `--max-tasks-per-child=50`) en colas `q_intake_realtime,q_labs_deferred,q_dead_letter`.

## Regla de Seguridad Obligatoria
- Mantén el Space en visibilidad **Private** en todo momento.
- Configura en **Settings → Variables and secrets** (jamás en Git):
  - Variables: `APP_ENV=production`, `GEMINI_MODEL=gemini-2.5-flash-lite`, `ALLOW_DEMO_FALLBACK=false`, `REDIS_TLS_CERT_REQS=CERT_REQUIRED`, `R2_BUCKET_PRIVATE=olimpo-v2-private`, `R2_BUCKET_PUBLIC=olimpo-v2-public`, `R2_PUBLIC_DOMAIN=media.olimpoenterprise.space`, `SMART_CARD_PUBLIC_BASE_URL=https://tarjeta.olimpoenterprise.space`, `CELERY_CONCURRENCY=2`.
  - Secrets: `DATABASE_URL`, `REDIS_URL`, `GEMINI_API_KEY`, `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_ENDPOINT_URL`, `OLIMPO_ENVELOPE_HMAC_SECRET`.
