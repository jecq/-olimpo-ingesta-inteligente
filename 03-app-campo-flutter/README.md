# 03-app-campo-flutter · App Móvil de Vendedores (eOlimpo Enterprise)

Módulo móvil en **Flutter** para vendedores en campo del ecosistema **Olimpo Ingesta Inteligente**. Implementa **auto-captura real de tarjetas** (sin depender de botón manual ni servicios externos como Google Drive) y **cola offline-first en SQLite** para trabajar en galerías comerciales, sótanos o zonas sin señal.

---

## Arquitectura (MVVM + Repository)

```text
03-app-campo-flutter/
├── pubspec.yaml
├── analysis_options.yaml
├── lib/
│   ├── main.dart                                   # Inyección de dependencias y shell de navegación
│   ├── core/app_config.dart                        # API_BASE_URL, SELLER_ID y DEFAULT_ZONE vía --dart-define
│   ├── domain/models/
│   │   ├── card_ingestion_result.dart              # Modelos de respuesta /ingest/card y /provision/preview
│   │   └── offline_capture_item.dart               # Entidad de cola local SQLite
│   ├── data/
│   │   ├── services/
│   │   │   ├── frame_stability_analyzer.dart       # Detector en vivo (Laplaciano + contraste + estabilidad MAD)
│   │   │   ├── ingesta_api_service.dart            # Cliente HTTP (POST /api/v1/ingest/card y /provision/preview)
│   │   │   ├── offline_queue_db.dart               # Persistencia SQLite (sqflite) + copia segura de imágenes
│   │   │   └── connectivity_service.dart           # Monitor de red (connectivity_plus)
│   │   └── repositories/
│   │       └── field_capture_repository.dart       # Orquestación offline-first y sincronización automática
│   └── ui/features/
│       ├── capture/
│       │   ├── view_models/auto_capture_view_model.dart
│       │   └── views/
│       │       ├── auto_capture_screen.dart        # Visor con marco 1.6:1, auto-disparo, ML Kit y galería
│       │       └── capture_result_sheet.dart       # Enrutamiento Opti[NN], brechas y contrato provision/preview
│       └── queue/
│           ├── view_models/offline_queue_view_model.dart
│           └── views/offline_queue_screen.dart     # Cola local con reintentos, estado de red y visor JSON
└── test/
    └── frame_stability_analyzer_test.dart          # Pruebas unitarias del detector de estabilidad
```

---

## Funcionalidades Clave

1. **Auto-captura en vivo (`CameraController.startImageStream` + `FrameStabilityAnalyzer`):**
   - Evalúa el plano de luminancia (`Y`) dentro del marco guía `1.6:1`: nitidez (varianza del Laplaciano), contraste/densidad de bordes y estabilidad entre fotogramas (MAD).
   - Al completarse los ciclos consecutivos estables, detiene el stream, dispara `takePicture()` automáticamente y envía la foto al repositorio.
   - Incluye switch **Auto-captura / Captura manual**, respaldo con **Google ML Kit Document Scanner** (`google_mlkit_document_scanner`) y carga desde **Galería**.
2. **Cola local Offline-First (`sqflite` + `connectivity_plus`):**
   - Copia cada foto a almacenamiento persistente de la aplicación antes de enviarla.
   - Si no hay red (ej. interior de galerías) o el backend no responde, guarda la captura en estado `pending` junto con `seller_id`, `zone`, `lat`, `lng`.
   - Al detectar recuperación de conectividad, sincroniza automáticamente contra `POST /api/v1/ingest/card`.
3. **Contrato de aprovisionamiento `Opti[NN]`:**
   - Permite inspeccionar en caliente la respuesta de `POST /api/v1/provision/preview` tanto al finalizar la captura como desde cualquier tarjeta sincronizada en la cola.

---

## Requisitos e Instrucciones de Ejecución

### 1. Instalar Flutter SDK (3.24+ / Dart 3.4+)
Verifica tu entorno:
```bash
flutter doctor
```

### 2. Generar carpetas nativas `android/` e `ios/` (si aún no están creadas)
```bash
cd 03-app-campo-flutter
flutter create --platforms=android,ios --org pe.eolimpo .
flutter pub get
```

### 3. Permisos nativos requeridos
- **Android (`android/app/src/main/AndroidManifest.xml`):**
  ```xml
  <uses-permission android:name="android.permission.INTERNET" />
  <uses-permission android:name="android.permission.CAMERA" />
  <uses-permission android:name="android.permission.ACCESS_FINE_LOCATION" />
  <uses-permission android:name="android.permission.ACCESS_COARSE_LOCATION" />
  ```
  *(Asegura `minSdk = 21` en `android/app/build.gradle` para `camera` y `google_mlkit_document_scanner`.)*
- **iOS (`ios/Runner/Info.plist`):**
  - `NSCameraUsageDescription`: *"Se requiere la cámara para escanear automáticamente tarjetas de negocio."*
  - `NSPhotoLibraryUsageDescription`: *"Se requiere acceso a fotos para cargar tarjetas desde galería."*
  - `NSLocationWhenInUseUsageDescription`: *"Se usa la ubicación opcional para registrar la zona de visita en campo."*

### 4. Ejecutar pruebas y análisis estático
```bash
flutter analyze
flutter test
```

### 5. Ejecutar la app apuntando a `01-ingesta-api`
- **Emulador Android** (`10.0.2.2` apunta al `localhost` de tu PC):
  ```bash
  flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000 --dart-define=SELLER_ID=VEND-LIM-001 --dart-define=DEFAULT_ZONE="Gamarra"
  ```
- **Dispositivo físico (por IP LAN o túnel HTTPS):**
  ```bash
  flutter run --dart-define=API_BASE_URL=https://tu-tunel-o-ip-local:8000 --dart-define=SELLER_ID=VEND-LIM-001
  ```
