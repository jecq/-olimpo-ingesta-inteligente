"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  Camera,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  ImagePlus,
  Loader2,
  MapPin,
  RefreshCw,
  Sparkles,
} from "lucide-react";
import { LiveCardAutoCapture } from "@/components/LiveCardAutoCapture";
import { ingestCard } from "@/lib/api";

const PIPELINE_STEPS = [
  {
    id: 0,
    title: "Subiendo fotografía de tarjeta",
    subtitle: "Enviando imagen y metadatos de campo al servicio FastAPI",
  },
  {
    id: 1,
    title: "Preprocesamiento OpenCV",
    subtitle: "Detección de bordes, corrección de perspectiva (homografía) y nitidez",
  },
  {
    id: 2,
    title: "Extracción IA con Gemini",
    subtitle: "Structured Outputs: perfil comercial, taxonomía Opti[NN] y hotspots",
  },
  {
    id: 3,
    title: "Recorte de SKUs y Auditoría Digital",
    subtitle: "Generando catálogo de mini-tienda y cotización modular en PEN",
  },
];

export default function UploadPage() {
  const router = useRouter();
  const nativeCameraInputRef = useRef<HTMLInputElement | null>(null);
  const galleryInputRef = useRef<HTMLInputElement | null>(null);

  // Auto-captura activada por defecto; toggle permite cambiar a Captura manual
  const [autoCaptureEnabled, setAutoCaptureEnabled] = useState(true);
  const [cameraRestartSignal, setCameraRestartSignal] = useState(0);

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [captureSource, setCaptureSource] = useState<"auto" | "manual" | "gallery" | null>(null);
  const [isDragging, setIsDragging] = useState(false);

  // Metadatos opcionales de vendedor en campo
  const [showMeta, setShowMeta] = useState(false);
  const [sellerId, setSellerId] = useState("VEND-LIM-001");
  const [zone, setZone] = useState("Lima Metropolitana");
  const [lat, setLat] = useState("");
  const [lng, setLng] = useState("");
  const [locating, setLocating] = useState(false);

  // Estado de progreso en tiempo real
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [activeStep, setActiveStep] = useState(0);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  // Avanza las fases visuales mientras el backend ejecuta el pipeline real
  useEffect(() => {
    if (!isSubmitting) return;
    const timers = [
      window.setTimeout(() => setActiveStep(1), 450),
      window.setTimeout(() => setActiveStep(2), 1200),
      window.setTimeout(() => setActiveStep(3), 2600),
    ];
    return () => timers.forEach((t) => window.clearTimeout(t));
  }, [isSubmitting]);

  const submitIngestion = useCallback(
    async (fileToUpload: File) => {
      setError(null);
      setIsSubmitting(true);
      setActiveStep(0);

      try {
        const formData = new FormData();
        formData.append("file", fileToUpload);
        if (sellerId.trim()) formData.append("seller_id", sellerId.trim());
        if (zone.trim()) formData.append("zone", zone.trim());
        if (lat.trim()) formData.append("lat", lat.trim());
        if (lng.trim()) formData.append("lng", lng.trim());

        const result = await ingestCard(formData);
        setActiveStep(PIPELINE_STEPS.length);
        if (typeof window !== "undefined") {
          window.location.assign(`/card-view/?id=${encodeURIComponent(result.ingestion_id)}`);
        } else {
          router.push(`/card-view/?id=${encodeURIComponent(result.ingestion_id)}`);
        }
      } catch (err) {
        setError(
          err instanceof Error
            ? err.message
            : "Ocurrió un error al procesar la tarjeta. Intenta nuevamente."
        );
        setIsSubmitting(false);
      }
    },
    [lat, lng, router, sellerId, zone]
  );

  const setCapturedPreview = useCallback((file: File, source: "auto" | "manual" | "gallery") => {
    setError(null);
    setSelectedFile(file);
    setCaptureSource(source);
    setPreviewUrl((prev) => {
      if (prev) URL.revokeObjectURL(prev);
      return URL.createObjectURL(file);
    });
  }, []);

  const handleLiveCaptureFile = useCallback(
    (file: File, mode: "auto" | "manual") => {
      setCapturedPreview(file, mode);
      if (mode === "auto") {
        // Envío automático inmediato al completarse la auto-captura
        void submitIngestion(file);
      }
    },
    [setCapturedPreview, submitIngestion]
  );

  const handleSelectGalleryFile = (file: File | null | undefined) => {
    if (!file) return;
    if (!file.type.startsWith("image/")) {
      setError("Selecciona una imagen válida (JPG, PNG o WebP).");
      return;
    }
    setCapturedPreview(file, "gallery");
  };

  const handleResetToLiveCamera = () => {
    setError(null);
    setSelectedFile(null);
    setCaptureSource(null);
    setPreviewUrl((prev) => {
      if (prev) URL.revokeObjectURL(prev);
      return null;
    });
    setCameraRestartSignal((n) => n + 1);
  };

  const handleGetGps = () => {
    if (typeof navigator === "undefined" || !navigator.geolocation) {
      setError("Tu navegador no soporta geolocalización automática.");
      return;
    }
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLat(pos.coords.latitude.toFixed(6));
        setLng(pos.coords.longitude.toFixed(6));
        setLocating(false);
      },
      () => {
        setError("No se pudo obtener la ubicación GPS. Puedes ingresar lat/lng manualmente.");
        setLocating(false);
      },
      { enableHighAccuracy: true, timeout: 8000 }
    );
  };

  const handleManualSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!selectedFile) {
      setError("Encuadra una tarjeta en la cámara o selecciona una imagen de tu galería.");
      return;
    }
    await submitIngestion(selectedFile);
  };

  return (
    <div className="mx-auto max-w-xl px-4 py-6 sm:py-10 space-y-6">
      <div className="space-y-1.5 text-center">
        <span className="inline-flex items-center gap-1.5 rounded-full bg-indigo-50 px-3 py-1 text-xs font-bold text-indigo-700">
          <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
          Auto-Captura Inteligente en Campo
        </span>
        <h1 className="text-2xl font-extrabold tracking-tight text-slate-900 sm:text-3xl">
          Digitalizar Tarjeta de Negocio
        </h1>
        <p className="text-sm text-slate-600">
          Encuadra la tarjeta dentro del marco guía: la cámara detecta estabilidad y nitidez para
          capturar y procesar automáticamente.
        </p>
      </div>

      <form
        onSubmit={handleManualSubmit}
        onDragOver={(e) => {
          e.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setIsDragging(false);
          handleSelectGalleryFile(e.dataTransfer.files?.[0]);
        }}
        className={`rounded-3xl border bg-white p-5 shadow-sm sm:p-6 space-y-5 transition ${
          isDragging ? "border-indigo-500 ring-2 ring-indigo-200" : "border-slate-200"
        }`}
      >
        {/* Inputs ocultos accesibles de respaldo (cámara nativa y galería) */}
        <input
          ref={nativeCameraInputRef}
          type="file"
          accept="image/*"
          capture="environment"
          aria-label="Tomar foto con cámara nativa"
          className="sr-only"
          onChange={(e) => handleSelectGalleryFile(e.target.files?.[0])}
        />
        <input
          ref={galleryInputRef}
          type="file"
          accept="image/jpeg,image/png,image/webp"
          aria-label="Seleccionar imagen desde galería"
          className="sr-only"
          onChange={(e) => handleSelectGalleryFile(e.target.files?.[0])}
        />

        {/* Visor de cámara en vivo o vista previa capturada */}
        {previewUrl ? (
          <div className="overflow-hidden rounded-2xl border border-indigo-200 bg-slate-900 p-4 text-center space-y-3">
            <img
              src={previewUrl}
              alt="Vista previa de la tarjeta capturada"
              className="mx-auto max-h-72 rounded-xl object-contain shadow-md"
            />
            <div className="flex flex-wrap items-center justify-center gap-2">
              <span className="rounded-full bg-emerald-500/20 px-3 py-1 text-xs font-bold text-emerald-300">
                {captureSource === "auto"
                  ? "Capturada automáticamente"
                  : captureSource === "manual"
                    ? "Captura manual lista"
                    : "Imagen desde galería"}
              </span>
              {!isSubmitting && (
                <>
                  <button
                    type="button"
                    onClick={handleResetToLiveCamera}
                    className="inline-flex min-h-[36px] items-center gap-1.5 rounded-full bg-white px-3 py-1 text-xs font-bold text-slate-900 hover:bg-slate-100"
                  >
                    <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                    Reactivar cámara
                  </button>
                  <button
                    type="button"
                    onClick={() => galleryInputRef.current?.click()}
                    className="inline-flex min-h-[36px] items-center gap-1.5 rounded-full bg-white/15 px-3 py-1 text-xs font-semibold text-white hover:bg-white/25"
                  >
                    <ImagePlus className="h-3.5 w-3.5" aria-hidden="true" />
                    Otra de galería
                  </button>
                </>
              )}
            </div>
          </div>
        ) : (
          <LiveCardAutoCapture
            autoCaptureEnabled={autoCaptureEnabled}
            onToggleAutoCapture={setAutoCaptureEnabled}
            disabled={isSubmitting}
            onCaptureFile={handleLiveCaptureFile}
            onOpenGallery={() => galleryInputRef.current?.click()}
            onOpenNativeCamera={() => nativeCameraInputRef.current?.click()}
            restartSignal={cameraRestartSignal}
          />
        )}

        {/* Metadatos opcionales de campo */}
        <div className="rounded-2xl border border-slate-200 bg-slate-50/70">
          <button
            type="button"
            aria-expanded={showMeta}
            onClick={() => setShowMeta((v) => !v)}
            className="flex min-h-[48px] w-full items-center justify-between px-4 py-3 text-left text-xs font-bold text-slate-700"
          >
            <span>Metadatos de vendedor y ubicación ({sellerId || "sin ID"})</span>
            {showMeta ? (
              <ChevronUp className="h-4 w-4 text-slate-500" aria-hidden="true" />
            ) : (
              <ChevronDown className="h-4 w-4 text-slate-500" aria-hidden="true" />
            )}
          </button>

          {showMeta && (
            <div className="border-t border-slate-200 px-4 py-4 space-y-3">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label
                    htmlFor="seller-id"
                    className="mb-1 block text-xs font-semibold text-slate-700"
                  >
                    ID Vendedor
                  </label>
                  <input
                    id="seller-id"
                    name="seller_id"
                    type="text"
                    value={sellerId}
                    onChange={(e) => setSellerId(e.target.value)}
                    placeholder="VEND-LIM-001"
                    autoCorrect="off"
                    spellCheck={false}
                    className="min-h-[46px] w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label
                    htmlFor="capture-zone"
                    className="mb-1 block text-xs font-semibold text-slate-700"
                  >
                    Zona / Distrito
                  </label>
                  <input
                    id="capture-zone"
                    name="zone"
                    type="text"
                    value={zone}
                    onChange={(e) => setZone(e.target.value)}
                    placeholder="Ej. Surco / Gamarra"
                    className="min-h-[46px] w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor="lat" className="mb-1 block text-xs font-semibold text-slate-700">
                    Latitud
                  </label>
                  <input
                    id="lat"
                    name="lat"
                    type="text"
                    inputMode="decimal"
                    value={lat}
                    onChange={(e) => setLat(e.target.value)}
                    placeholder="-12.046374"
                    className="min-h-[46px] w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label htmlFor="lng" className="mb-1 block text-xs font-semibold text-slate-700">
                    Longitud
                  </label>
                  <input
                    id="lng"
                    name="lng"
                    type="text"
                    inputMode="decimal"
                    value={lng}
                    onChange={(e) => setLng(e.target.value)}
                    placeholder="-77.042793"
                    className="min-h-[46px] w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
                  />
                </div>
              </div>

              <button
                type="button"
                onClick={handleGetGps}
                disabled={locating}
                className="inline-flex min-h-[42px] items-center gap-1.5 rounded-xl border border-indigo-200 bg-indigo-50 px-3.5 py-2 text-xs font-bold text-indigo-700 hover:bg-indigo-100"
              >
                {locating ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                ) : (
                  <MapPin className="h-3.5 w-3.5" aria-hidden="true" />
                )}
                Capturar GPS actual
              </button>
            </div>
          )}
        </div>

        {/* Progreso en tiempo real */}
        {isSubmitting && (
          <div
            role="status"
            aria-live="polite"
            className="rounded-2xl border border-indigo-200 bg-indigo-50/70 p-4 space-y-3"
          >
            <div className="flex items-center justify-between text-xs font-bold text-indigo-900">
              <span>Procesando ingesta inteligente...</span>
              <span>
                {Math.min(100, Math.round(((activeStep + 1) / PIPELINE_STEPS.length) * 100))}%
              </span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-indigo-100">
              <div
                className="h-full rounded-full bg-indigo-600 transition-all duration-500"
                style={{
                  width: `${Math.min(100, ((activeStep + 1) / PIPELINE_STEPS.length) * 100)}%`,
                }}
              />
            </div>

            <ol className="space-y-2 pt-1">
              {PIPELINE_STEPS.map((step, idx) => {
                const done = activeStep > idx;
                const current = activeStep === idx;
                return (
                  <li key={step.id} className="flex items-start gap-2.5 text-xs">
                    {done ? (
                      <CheckCircle2
                        className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600"
                        aria-hidden="true"
                      />
                    ) : current ? (
                      <Loader2
                        className="mt-0.5 h-4 w-4 shrink-0 animate-spin text-indigo-600"
                        aria-hidden="true"
                      />
                    ) : (
                      <span
                        className="mt-1 ml-0.5 h-2.5 w-2.5 shrink-0 rounded-full bg-slate-300"
                        aria-hidden="true"
                      />
                    )}
                    <div>
                      <p
                        className={`font-semibold ${
                          done || current ? "text-slate-900" : "text-slate-400"
                        }`}
                      >
                        {step.title}
                      </p>
                      <p className="text-[11px] text-slate-500">{step.subtitle}</p>
                    </div>
                  </li>
                );
              })}
            </ol>
          </div>
        )}

        {/* Errores accesibles */}
        {error && (
          <div
            role="alert"
            aria-live="assertive"
            className="flex items-start gap-2.5 rounded-2xl border border-rose-200 bg-rose-50 p-3.5 text-xs text-rose-800"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        {/* Botón de envío manual cuando el usuario subió desde galería, capturó manualmente o reintenta tras error */}
        {selectedFile && !isSubmitting && (
          <button
            type="submit"
            className="inline-flex min-h-[52px] w-full items-center justify-center gap-2 rounded-2xl bg-gradient-to-r from-indigo-600 to-violet-600 px-6 py-3.5 text-sm font-bold text-white shadow-md transition hover:from-indigo-700 hover:to-violet-700"
          >
            <Sparkles className="h-4 w-4" aria-hidden="true" />
            {error ? "Reintentar envío a 01-ingesta-api" : "Procesar Tarjeta con IA"}
          </button>
        )}

        {/* Acceso alternativo rápido a galería/cámara nativa cuando la cámara en vivo está abierta */}
        {!previewUrl && !isSubmitting && (
          <div className="flex items-center justify-center gap-4 pt-1 text-xs text-slate-500">
            <button
              type="button"
              onClick={() => galleryInputRef.current?.click()}
              className="inline-flex items-center gap-1 font-semibold text-indigo-700 hover:underline"
            >
              <ImagePlus className="h-3.5 w-3.5" aria-hidden="true" />
              Subir imagen desde galería
            </button>
            <span aria-hidden="true">·</span>
            <button
              type="button"
              onClick={() => nativeCameraInputRef.current?.click()}
              className="inline-flex items-center gap-1 font-semibold text-slate-700 hover:underline"
            >
              <Camera className="h-3.5 w-3.5" aria-hidden="true" />
              Cámara del sistema
            </button>
          </div>
        )}
      </form>
    </div>
  );
}
