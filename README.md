# Olimpo Ingesta Inteligente (MVP)

Parte del ecosistema **eOlimpo Enterprise**. Convierte la fotografía de una tarjeta de negocio física en una **Tarjeta Viva interactiva + Mini-Tienda instantánea**, clasifica automáticamente el comercio contra la taxonomía SaaS `Opti[NN]`, audita sus brechas digitales y genera una cotización comercial en Soles (PEN) lista para compartir por WhatsApp.

---

## Arquitectura del Monorepo

```text
olimpo-ingesta-inteligente/
├── 01-ingesta-api/          # Backend Python 3.11 + FastAPI + OpenCV + Gemini 2.5 Flash + SQLite
│   ├── app/
│   │   ├── api/routes.py    # Endpoints REST (/ingest/card, /cards, /provision/preview, /config/*)
│   │   ├── db/              # SQLAlchemy 2.0 (SQLite por defecto, listo para PostgreSQL + RLS)
│   │   ├── services/
│   │   │   ├── vision.py           # OpenCV: bordes, homografía (perspectiva), CLAHE + unsharp, recortes SKU
│   │   │   ├── gemini_extractor.py # google-genai SDK (gemini-2.5-flash) con JSON Schema estricto
│   │   │   ├── taxonomy.py         # Enrutamiento determinístico contra taxonomy.json
│   │   │   ├── audit.py            # Auditoría digital y cotizador PEN desde tarifario.json
│   │   │   └── provision.py        # Contrato JSON webhook desacoplado para Opti[NN]
│   │   ├── config.py
│   │   ├── schemas.py
│   │   └── main.py
│   ├── tests/test_ingest.py # Pruebas unitarias e integración (pytest)
│   ├── taxonomy.json        # Verticales SaaS (OptiAbarrotes..OptiGastro + OptiCore)
│   ├── tarifario.json       # Tarifario modular e integral en PEN
│   ├── Dockerfile
│   └── .env.example
├── 02-tarjeta-viva-web/     # Frontend Next.js 15 (App Router) + Tailwind CSS
│   ├── src/
│   │   ├── app/
│   │   │   ├── page.tsx            # Inicio + listado de Tarjetas Vivas recientes
│   │   │   ├── upload/page.tsx     # Auto-captura en vivo (getUserMedia) + toggle manual + galería
│   │   │   └── card/[id]/page.tsx  # Tarjeta Viva clicable + Mini-Tienda + Panel Vendedor
│   │   ├── components/
│   │   │   ├── LiveCardAutoCapture.tsx   # Marco guía + detector en cliente de estabilidad y nitidez
│   │   │   ├── InteractiveCardCanvas.tsx # Capa de hotspots transparentes con pulso sutil
│   │   │   ├── QuickBuyModal.tsx         # Modal nativo de compra rápida (Yape/Plin/Tarjeta simulado)
│   │   │   ├── SellerPanel.tsx           # Enrutamiento Opti[NN], brechas, cotización WhatsApp y contrato JSON
│   │   │   └── CardWorkspace.tsx
│   │   └── lib/
│   │       ├── api.ts
│   │       └── cardFrameAnalyzer.ts      # Varianza Laplaciana, contraste y MAD entre fotogramas
│   ├── Dockerfile
│   └── .env.example
├── 03-app-campo-flutter/    # App móvil Flutter de vendedores (auto-captura ML Kit/cámara + cola offline SQLite)
│   ├── lib/
│   │   ├── core/app_config.dart
│   │   ├── domain/models/          # CardIngestionResult, ProvisionPreviewResult, OfflineCaptureItem
│   │   ├── data/                   # IngestaApiService, OfflineQueueDb, FrameStabilityAnalyzer, FieldCaptureRepository
│   │   └── ui/features/            # AutoCaptureScreen (MVVM) + OfflineQueueScreen
│   ├── test/frame_stability_analyzer_test.dart
│   └── README.md
├── docker-compose.yml
├── .env.example
└── README.md
```

> **Nota de arquitectura (Fase 2):** El diseño desacoplado de `01-ingesta-api` permite conectar directamente la futura app móvil `03-app-campo-flutter` al mismo endpoint `POST /api/v1/ingest/card` y migrar SQLite a PostgreSQL con Row-Level Security (RLS) usando las columnas indexadas `tenant_id` y `seller_id`.

---

## Requisitos Previos

- **Opción A (Docker — recomendada):** Docker Desktop / Docker Compose v2.
- **Opción B (Local sin Docker):** Python 3.11+ y Node.js 20+ (npm).
- **API Key de Google Gemini:** Consíguela en Google AI Studio.
  - *Modo Demo Integrado:* Si dejas `GEMINI_API_KEY` vacío o en `demo` con `ALLOW_DEMO_FALLBACK=true`, la API ejecuta OpenCV real y devuelve un payload estructurado de demostración para probar el flujo completo de inmediato. En producción establece `ALLOW_DEMO_FALLBACK=false`.

---

## Despliegue 100% en Línea 24/7 (Railway + Cloudflare Pages)

### 1. Backend `/01-ingesta-api` en Railway
1. Crea un servicio en **Railway** conectado a este repositorio con **Root Directory:** `01-ingesta-api`.
2. Railway detectará automáticamente `01-ingesta-api/railway.json` y `01-ingesta-api/Dockerfile` (incluye `opencv-contrib-python-headless`, `psycopg[binary]`, `boto3` y `FSRCNN_x2.pb` pre-descargado en `/app/models/`).
3. Agrega PostgreSQL (servicio Postgres de Railway o **Supabase**) y carga las variables de `01-ingesta-api/.env.example` (`GEMINI_API_KEY`, `DATABASE_URL`, `ALLOWED_ORIGINS`, `STORAGE_BACKEND=r2` o `supabase` y credenciales de storage).
4. Verifica salud en `https://<tu-servicio>.up.railway.app/health`.

### 2. Frontend `/02-tarjeta-viva-web` en Cloudflare Pages
1. Crea un proyecto en **Cloudflare Pages** conectado a este repositorio:
   - **Root directory:** `02-tarjeta-viva-web`
   - **Build command:** `npm run build`
   - **Build output directory:** `out`
2. Define la variable de entorno:
   - `NEXT_PUBLIC_API_BASE_URL=https://<tu-servicio>.up.railway.app`
3. Las rutas dinámicas `/card/<ingestion_id>` compartidas por WhatsApp se resuelven automáticamente mediante `02-tarjeta-viva-web/public/_redirects`.

---

## Opción 1: Levantar todo con Docker Compose

1. Crea el archivo `.env` en la raíz a partir del ejemplo:

```bash
cp .env.example .env
```

*(En Windows PowerShell: `Copy-Item .env.example .env`)*

2. Edita `.env` y coloca tu `GEMINI_API_KEY` real (o déjalo en modo demo para probar).

3. Construye y levanta ambos servicios:

```bash
docker compose up --build
```

4. Abre en tu navegador:
   - **Web App (Tarjeta Viva):** http://localhost:3000 (y captura directa en http://localhost:3000/upload)
   - **API Swagger / OpenAPI:** http://localhost:8000/docs
   - **Healthcheck API:** http://localhost:8000/health

---

## Opción 2: Levantar servicios en local (sin Docker)

### 1. Backend (`01-ingesta-api`)

```powershell
cd 01-ingesta-api
Copy-Item .env.example .env
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

*(En macOS / Linux usa `source .venv/bin/activate` en lugar de `.\.venv\Scripts\Activate.ps1`.)*

### 2. Frontend (`02-tarjeta-viva-web`)

En una segunda terminal:

```powershell
cd 02-tarjeta-viva-web
Copy-Item .env.example .env.local
npm install
npm run dev
```

Abre http://localhost:3000/upload para escanear o subir tu primera tarjeta.

---

## Ejecutar Pruebas Unitarias del Backend

```powershell
cd 01-ingesta-api
.\.venv\Scripts\pytest.exe -v
```

Las pruebas verifican:
- `GET /health` y carga de `taxonomy.json` (8 verticales) + `tarifario.json` (`PEN`).
- `POST /api/v1/ingest/card` con imagen sintética inclinada: rectificación por homografía OpenCV, guardado en `/static/cards/`, recortes SKU en `/static/crops/`, persistencia en SQLite, URLs de acción normalizadas y cálculo de brechas/cotización.
- `GET /api/v1/cards/{ingestion_id}` y manejo de `404`.
- `POST /api/v1/provision/preview` generando el contrato webhook para el SaaS `Opti[NN]`.
- Rechazo limpio (`400`) de archivos que no son imágenes.

---

## Endpoints Principales de `01-ingesta-api`

| Método | Ruta | Descripción |
| :--- | :--- | :--- |
| `GET` | `/health` | Estado del servicio, modelo Gemini y configuración |
| `POST` | `/api/v1/ingest/card` | Recibe `file` + metadatos (`seller_id`, `zone`, `lat`, `lng`), ejecuta OpenCV + Gemini + recorte SKUs + auditoría y persiste |
| `GET` | `/api/v1/cards` | Lista las tarjetas ingeridas más recientes |
| `GET` | `/api/v1/cards/{ingestion_id}` | Obtiene el detalle completo de una Tarjeta Viva |
| `POST` | `/api/v1/provision/preview` | Genera el contrato JSON webhook simulado para el SaaS `Opti[NN]` correspondiente |
| `GET` | `/api/v1/config/taxonomy` | Devuelve `taxonomy.json` activo |
| `GET` | `/api/v1/config/tarifario` | Devuelve `tarifario.json` activo |
