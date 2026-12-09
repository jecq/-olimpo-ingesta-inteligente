"use client";

import { useCallback, useEffect, useId, useRef, useState } from "react";
import {
  Camera,
  CameraOff,
  CheckCircle2,
  Focus,
  ImagePlus,
  Loader2,
  RefreshCw,
  ScanLine,
  Sparkles,
} from "lucide-react";
import {
  AUTO_CAPTURE_CONFIG,
  analyzeCardFrame,
  captureVideoFrameAsFile,
  sampleGrayscaleCardRoi,
  type FrameAnalysisMetrics,
} from "@/lib/cardFrameAnalyzer";

export type AutoCapturePhase =
  | "initializing"
  | "searching"
  | "adjusting"
  | "stabilizing"
  | "capturing"
  | "captured"
  | "manual_ready"
  | "unavailable";

interface LiveCardAutoCaptureProps {
  autoCaptureEnabled: boolean;
  onToggleAutoCapture: (enabled: boolean) => void;
  disabled?: boolean;
  onCaptureFile: (file: File, mode: "auto" | "manual") => void;
  onOpenGallery: () => void;
  onOpenNativeCamera: () => void;
  restartSignal?: number;
}

export function LiveCardAutoCapture({
  autoCaptureEnabled,
  onToggleAutoCapture,
  disabled = false,
  onCaptureFile,
  onOpenGallery,
  onOpenNativeCamera,
  restartSignal = 0,
}: LiveCardAutoCaptureProps) {
  const toggleId = useId();
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const workCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const captureCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const prevGrayRef = useRef<Uint8Array | null>(null);
  const stableCyclesRef = useRef(0);
  const captureLockRef = useRef(false);

  const [phase, setPhase] = useState<AutoCapturePhase>("initializing");
  const [cameraError, setCameraError] = useState<string | null>(null);
  const [stabilityProgress, setStabilityProgress] = useState(0);
  const [metrics, setMetrics] = useState<FrameAnalysisMetrics | null>(null);
  const [streamActive, setStreamActive] = useState(false);

  const stopCamera = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.pause();
      videoRef.current.srcObject = null;
    }
    prevGrayRef.current = null;
    stableCyclesRef.current = 0;
    setStabilityProgress(0);
    setStreamActive(false);
  }, []);

  const startCamera = useCallback(async () => {
    stopCamera();
    captureLockRef.current = false;
    setCameraError(null);
    setPhase("initializing");

    if (
      typeof navigator === "undefined" ||
      !navigator.mediaDevices ||
      !navigator.mediaDevices.getUserMedia
    ) {
      setCameraError(
        "Tu navegador o conexión actual no habilita cámara en vivo (requiere HTTPS o dispositivo con cámara)."
      );
      setPhase("unavailable");
      return;
    }

    try {
      let mediaStream: MediaStream;
      try {
        mediaStream = await navigator.mediaDevices.getUserMedia({
          video: {
            facingMode: { ideal: "environment" },
            width: { ideal: 1920, min: 1280 },
            height: { ideal: 1080, min: 720 },
          },
          audio: false,
        });
      } catch {
        try {
          mediaStream = await navigator.mediaDevices.getUserMedia({
            video: {
              facingMode: { ideal: "environment" },
              width: { ideal: 1920 },
              height: { ideal: 1080 },
            },
            audio: false,
          });
        } catch {
          // Respaldo genérico para webcams de escritorio sin cámara trasera
          mediaStream = await navigator.mediaDevices.getUserMedia({
            video: true,
            audio: false,
          });
        }
      }

      streamRef.current = mediaStream;
      const video = videoRef.current;
      if (video) {
        video.srcObject = mediaStream;
        await video.play();
      }
      setStreamActive(true);
      setPhase(autoCaptureEnabled ? "searching" : "manual_ready");
    } catch (err) {
      const msg =
        err instanceof DOMException && err.name === "NotAllowedError"
          ? "Permiso de cámara denegado. Habilita la cámara o sube la foto desde tu galería."
          : "No se detectó una cámara disponible en este dispositivo. Puedes subir una imagen desde galería.";
      setCameraError(msg);
      setPhase("unavailable");
    }
  }, [autoCaptureEnabled, stopCamera]);

  // Inicia cámara al montar o cuando el padre solicita reiniciar captura
  useEffect(() => {
    startCamera();
    return () => {
      stopCamera();
    };
  }, [restartSignal, startCamera, stopCamera]);

  // Actualiza fase cuando el usuario cambia el switch Auto/Manual con cámara activa
  useEffect(() => {
    if (!streamActive || captureLockRef.current) return;
    stableCyclesRef.current = 0;
    prevGrayRef.current = null;
    setStabilityProgress(0);
    setPhase(autoCaptureEnabled ? "searching" : "manual_ready");
  }, [autoCaptureEnabled, streamActive]);

  const executeCapture = useCallback(
    async (mode: "auto" | "manual") => {
      if (captureLockRef.current || disabled) return;
      const video = videoRef.current;
      const captureCanvas = captureCanvasRef.current;
      if (!video || !captureCanvas || video.readyState < 2) return;

      captureLockRef.current = true;
      setPhase("capturing");

      try {
        const file = await captureVideoFrameAsFile(
          video,
          captureCanvas,
          mode === "auto" ? "tarjeta-autocaptura" : "tarjeta-manual",
          0.95
        );
        // Detiene el stream inmediatamente tras capturar el fotograma
        stopCamera();
        setPhase("captured");
        onCaptureFile(file, mode);
      } catch (err) {
        captureLockRef.current = false;
        setCameraError(
          err instanceof Error ? err.message : "No se pudo capturar el fotograma de la cámara."
        );
        setPhase(autoCaptureEnabled ? "searching" : "manual_ready");
      }
    },
    [autoCaptureEnabled, disabled, onCaptureFile, stopCamera]
  );

  // Bucle de análisis de nitidez + contraste + estabilidad entre fotogramas
  useEffect(() => {
    if (!streamActive || !autoCaptureEnabled || disabled) return;

    const timer = window.setInterval(() => {
      if (captureLockRef.current) return;
      const video = videoRef.current;
      const workCanvas = workCanvasRef.current;
      if (!video || !workCanvas || video.readyState < 2) return;

      const gray = sampleGrayscaleCardRoi(video, workCanvas, 160, 100);
      if (!gray) return;

      const result = analyzeCardFrame(gray, 160, 100, prevGrayRef.current, AUTO_CAPTURE_CONFIG);
      prevGrayRef.current = gray;
      setMetrics(result);

      if (result.readyForCapture) {
        stableCyclesRef.current += 1;
        const pct = Math.min(
          100,
          Math.round((stableCyclesRef.current / AUTO_CAPTURE_CONFIG.requiredStableCycles) * 100)
        );
        setStabilityProgress(pct);
        setPhase("stabilizing");

        if (stableCyclesRef.current >= AUTO_CAPTURE_CONFIG.requiredStableCycles) {
          void executeCapture("auto");
        }
      } else {
        // Decaimiento suave para tolerar micro-vibraciones sin reiniciar bruscamente a 0
        stableCyclesRef.current = Math.max(0, stableCyclesRef.current - 2);
        const pct = Math.round(
          (stableCyclesRef.current / AUTO_CAPTURE_CONFIG.requiredStableCycles) * 100
        );
        setStabilityProgress(pct);

        if (result.hasCardContent) {
          setPhase("adjusting");
        } else {
          setPhase("searching");
        }
      }
    }, AUTO_CAPTURE_CONFIG.intervalMs);

    return () => window.clearInterval(timer);
  }, [streamActive, autoCaptureEnabled, disabled, executeCapture]);

  const statusConfig = (() => {
    switch (phase) {
      case "initializing":
        return {
          badge: "Iniciando cámara...",
          hint: "Autoriza el acceso a la cámara trasera para activar la auto-captura.",
          borderClass: "border-white/50",
          badgeClass: "bg-slate-900/80 text-white",
        };
      case "searching":
        return {
          badge: "Buscando tarjeta",
          hint: "Coloca la tarjeta centrada dentro del marco guía con buena luz.",
          borderClass: "border-white/80",
          badgeClass: "bg-slate-900/85 text-white",
        };
      case "adjusting":
        return {
          badge: metrics && !metrics.isSharp ? "Enfocando tarjeta..." : "Mantén el pulso quieto",
          hint:
            metrics && !metrics.isSharp
              ? "Acerca o aleja ligeramente hasta que el texto se vea nítido."
              : "Tarjeta detectada — sostén firme un segundo.",
          borderClass: "border-amber-400",
          badgeClass: "bg-amber-500 text-slate-950",
        };
      case "stabilizing":
        return {
          badge: `Estabilizando ${stabilityProgress}%`,
          hint: "¡Perfecto! No muevas el dispositivo, capturando al completar...",
          borderClass: "border-emerald-400",
          badgeClass: "bg-emerald-500 text-slate-950",
        };
      case "capturing":
        return {
          badge: "Capturando automáticamente...",
          hint: "Congelando fotograma nítido y enviando al motor de ingesta.",
          borderClass: "border-emerald-300",
          badgeClass: "bg-indigo-600 text-white",
        };
      case "manual_ready":
        return {
          badge: "Modo captura manual",
          hint: "Encuadra la tarjeta y toca el botón Capturar cuando estés listo.",
          borderClass: "border-indigo-300",
          badgeClass: "bg-indigo-600 text-white",
        };
      case "captured":
        return {
          badge: "Fotograma capturado",
          hint: "Cámara en pausa mientras se procesa la tarjeta.",
          borderClass: "border-emerald-400",
          badgeClass: "bg-emerald-600 text-white",
        };
      case "unavailable":
      default:
        return {
          badge: "Cámara en vivo no disponible",
          hint: cameraError || "Usa la cámara nativa o selecciona una imagen de tu galería.",
          borderClass: "border-slate-500",
          badgeClass: "bg-amber-600 text-white",
        };
    }
  })();

  return (
    <section aria-label="Visor de captura automática de tarjetas" className="space-y-3">
      {/* Barra superior con Toggle Auto-captura / Captura manual */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-slate-200 bg-slate-50 px-3.5 py-2.5">
        <div className="flex items-center gap-2.5">
          <input
            id={toggleId}
            type="checkbox"
            checked={autoCaptureEnabled}
            disabled={disabled}
            onChange={(e) => onToggleAutoCapture(e.target.checked)}
            {...({ switch: "" } as Record<string, string>)}
            className="h-5 w-9 cursor-pointer accent-indigo-600"
          />
          <label htmlFor={toggleId} className="cursor-pointer select-none leading-tight">
            <span className="block text-xs font-bold text-slate-900">
              {autoCaptureEnabled ? "Auto-captura activada" : "Captura manual"}
            </span>
            <span className="block text-[11px] text-slate-500">
              {autoCaptureEnabled
                ? "Dispara sola al detectar tarjeta nítida y estable"
                : "Disparo manual con botón de obturador"}
            </span>
          </label>
        </div>

        <button
          type="button"
          disabled={disabled}
          onClick={onOpenGallery}
          className="inline-flex min-h-[38px] items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3 py-1.5 text-xs font-bold text-slate-700 hover:bg-slate-100 disabled:opacity-50"
        >
          <ImagePlus className="h-3.5 w-3.5 text-indigo-600" aria-hidden="true" />
          Galería
        </button>
      </div>

      {/* Canvases ocultos para análisis ligero y captura HD */}
      <canvas ref={workCanvasRef} className="hidden" aria-hidden="true" />
      <canvas ref={captureCanvasRef} className="hidden" aria-hidden="true" />

      {/* Visor de cámara en vivo o fallback */}
      {phase === "unavailable" ? (
        <div className="rounded-2xl border-2 border-dashed border-slate-300 bg-slate-50 p-6 text-center space-y-4">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-amber-100 text-amber-700">
            <CameraOff className="h-6 w-6" aria-hidden="true" />
          </div>
          <div className="space-y-1">
            <p className="text-sm font-bold text-slate-900">Cámara en vivo no disponible</p>
            <p className="text-xs text-slate-600">{cameraError}</p>
          </div>
          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
            <button
              type="button"
              onClick={startCamera}
              className="inline-flex min-h-[46px] items-center justify-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-bold text-slate-700 hover:bg-slate-100"
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              Reintentar
            </button>
            <button
              type="button"
              onClick={onOpenNativeCamera}
              className="inline-flex min-h-[46px] items-center justify-center gap-1.5 rounded-xl bg-indigo-600 px-3 py-2 text-xs font-bold text-white hover:bg-indigo-700"
            >
              <Camera className="h-3.5 w-3.5" aria-hidden="true" />
              Cámara nativa
            </button>
            <button
              type="button"
              onClick={onOpenGallery}
              className="inline-flex min-h-[46px] items-center justify-center gap-1.5 rounded-xl border border-indigo-200 bg-indigo-50 px-3 py-2 text-xs font-bold text-indigo-700 hover:bg-indigo-100"
            >
              <ImagePlus className="h-3.5 w-3.5" aria-hidden="true" />
              Subir archivo
            </button>
          </div>
        </div>
      ) : (
        <div className="relative overflow-hidden rounded-2xl bg-slate-950 shadow-lg">
          <div className="relative aspect-[4/3] w-full sm:aspect-[16/11]">
            <video
              ref={videoRef}
              playsInline
              muted
              autoPlay
              className="h-full w-full object-cover"
            />

            {/* Estado de carga inicial */}
            {phase === "initializing" && (
              <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-slate-950/80 text-white">
                <Loader2 className="h-7 w-7 animate-spin text-indigo-400" aria-hidden="true" />
                <span className="text-xs font-semibold">Activando cámara trasera...</span>
              </div>
            )}

            {/* Marco guía de tarjeta con viñeta exterior */}
            {streamActive && (
              <div className="pointer-events-none absolute inset-0 flex items-center justify-center p-5">
                <div
                  className={`relative w-[86%] max-w-[440px] aspect-[1.6/1] rounded-2xl border-2 transition-colors duration-200 ${statusConfig.borderClass}`}
                  style={{
                    boxShadow: "0 0 0 9999px rgba(15, 23, 42, 0.56)",
                  }}
                >
                  {/* Esquinas reforzadas */}
                  <span className="absolute -left-0.5 -top-0.5 h-6 w-6 rounded-tl-2xl border-l-4 border-t-4 border-current" />
                  <span className="absolute -right-0.5 -top-0.5 h-6 w-6 rounded-tr-2xl border-r-4 border-t-4 border-current" />
                  <span className="absolute -bottom-0.5 -left-0.5 h-6 w-6 rounded-bl-2xl border-b-4 border-l-4 border-current" />
                  <span className="absolute -bottom-0.5 -right-0.5 h-6 w-6 rounded-br-2xl border-b-4 border-r-4 border-current" />

                  {/* Barra de estabilización dentro del marco */}
                  {autoCaptureEnabled && (phase === "stabilizing" || stabilityProgress > 0) && (
                    <div className="absolute inset-x-4 bottom-3 h-2 overflow-hidden rounded-full bg-black/45 backdrop-blur-sm">
                      <div
                        className="h-full rounded-full bg-emerald-400 transition-all duration-150"
                        style={{ width: `${stabilityProgress}%` }}
                      />
                    </div>
                  )}
                </div>
              </div>
            )}

            {/* Etiqueta flotante de estado en tiempo real */}
            <div
              role="status"
              aria-live="polite"
              className="pointer-events-none absolute inset-x-3 top-3 flex justify-center"
            >
              <span
                className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-bold shadow-md backdrop-blur-md transition-colors ${statusConfig.badgeClass}`}
              >
                {phase === "stabilizing" ? (
                  <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                ) : phase === "capturing" ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                ) : phase === "adjusting" ? (
                  <Focus className="h-3.5 w-3.5" aria-hidden="true" />
                ) : autoCaptureEnabled ? (
                  <ScanLine className="h-3.5 w-3.5" aria-hidden="true" />
                ) : (
                  <Camera className="h-3.5 w-3.5" aria-hidden="true" />
                )}
                {statusConfig.badge}
              </span>
            </div>
          </div>

          {/* Barra inferior con telemetría y controles */}
          <div className="flex flex-wrap items-center justify-between gap-2 bg-slate-900 px-4 py-3 text-xs text-slate-200">
            <div className="min-w-0 flex-1">
              <p className="truncate font-medium text-white">{statusConfig.hint}</p>
              {autoCaptureEnabled && metrics && streamActive && (
                <div className="mt-1 flex flex-wrap items-center gap-2 text-[10px] text-slate-400">
                  <span className={metrics.hasCardContent ? "text-emerald-400" : "text-slate-400"}>
                    • Tarjeta: {metrics.hasCardContent ? "OK" : "Buscando"}
                  </span>
                  <span className={metrics.isSharp ? "text-emerald-400" : "text-amber-300"}>
                    • Nitidez: {Math.round(metrics.sharpness)}
                  </span>
                  <span className={metrics.isStable ? "text-emerald-400" : "text-amber-300"}>
                    • Pulso: {metrics.isStable ? "Estable" : "En movimiento"}
                  </span>
                </div>
              )}
            </div>

            {/* Botón de disparo manual (visible siempre como respaldo rápido o protagonista en modo manual) */}
            {streamActive && (
              <button
                type="button"
                disabled={disabled}
                onClick={() => void executeCapture("manual")}
                className={`inline-flex min-h-[44px] shrink-0 items-center gap-1.5 rounded-xl px-4 py-2 text-xs font-bold shadow-sm transition disabled:opacity-50 ${
                  autoCaptureEnabled
                    ? "border border-white/25 bg-white/10 text-white hover:bg-white/20"
                    : "bg-indigo-600 text-white hover:bg-indigo-500"
                }`}
              >
                {autoCaptureEnabled ? (
                  <>
                    <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                    Capturar ya
                  </>
                ) : (
                  <>
                    <Camera className="h-4 w-4" aria-hidden="true" />
                    Capturar tarjeta
                  </>
                )}
              </button>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
