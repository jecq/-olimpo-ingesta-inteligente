"use client";

import { useCallback, useEffect, useId, useRef, useState } from "react";
import {
  Camera,
  CameraOff,
  CheckCircle2,
  Focus,
  ImagePlus,
  Loader2,
  Play,
  RefreshCw,
  ScanLine,
  Sparkles,
  Square,
} from "lucide-react";
import {
  AUTO_CAPTURE_CONFIG,
  analyzeCardFrame,
  captureVideoFrameAsFile,
  sampleGrayscaleCardRoi,
  type FrameAnalysisMetrics,
} from "@/lib/cardFrameAnalyzer";
import type { AssetType } from "@/types/v2";

const AUTO_CAPTURE_WARMUP_MS = 2500;

export type AutoCapturePhase =
  | "standby"
  | "initializing"
  | "warming_up"
  | "searching"
  | "adjusting"
  | "stabilizing"
  | "capturing"
  | "captured"
  | "manual_ready"
  | "unavailable";

interface LiveCardAutoCaptureProps {
  assetType: Exclude<AssetType, "CATALOG_FILE">;
  autoCaptureEnabled: boolean;
  onToggleAutoCapture: (enabled: boolean) => void;
  disabled?: boolean;
  onCaptureFile: (file: File, mode: "auto" | "manual") => void;
  onOpenGallery: () => void;
  onOpenNativeCamera: () => void;
  restartSignal?: number;
  autoStart?: boolean;
}

export function LiveCardAutoCapture({
  assetType,
  autoCaptureEnabled,
  onToggleAutoCapture,
  disabled = false,
  onCaptureFile,
  onOpenGallery,
  onOpenNativeCamera,
  restartSignal = 0,
  autoStart = false,
}: LiveCardAutoCaptureProps) {
  const toggleId = useId();
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const workCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const captureCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const prevGrayRef = useRef<Uint8Array | null>(null);
  const stableCyclesRef = useRef(0);
  const captureLockRef = useRef(false);
  const warmupUntilRef = useRef(0);
  const cameraSessionRef = useRef(0);
  const autoCaptureEnabledRef = useRef(autoCaptureEnabled);

  const [phase, setPhase] = useState<AutoCapturePhase>(autoStart ? "initializing" : "standby");
  const [cameraError, setCameraError] = useState<string | null>(null);
  const [stabilityProgress, setStabilityProgress] = useState(0);
  const [warmupSecondsLeft, setWarmupSecondsLeft] = useState(0);
  const [metrics, setMetrics] = useState<FrameAnalysisMetrics | null>(null);
  const [streamActive, setStreamActive] = useState(false);

  useEffect(() => {
    autoCaptureEnabledRef.current = autoCaptureEnabled;
  }, [autoCaptureEnabled]);

  const stopCamera = useCallback(() => {
    cameraSessionRef.current += 1;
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
    warmupUntilRef.current = 0;
    setStabilityProgress(0);
    setWarmupSecondsLeft(0);
    setMetrics(null);
    setStreamActive(false);
  }, []);

  const handlePauseScanner = useCallback(() => {
    stopCamera();
    captureLockRef.current = false;
    setCameraError(null);
    setPhase("standby");
  }, [stopCamera]);

  const startCamera = useCallback(async () => {
    stopCamera();
    const mySession = cameraSessionRef.current;
    captureLockRef.current = false;
    setCameraError(null);
    setPhase("initializing");

    if (
      typeof navigator === "undefined" ||
      !navigator.mediaDevices ||
      !navigator.mediaDevices.getUserMedia
    ) {
      setCameraError(
        "Tu navegador actual no habilita cámara en vivo (usa HTTPS o el botón de cámara nativa)."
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
          mediaStream = await navigator.mediaDevices.getUserMedia({
            video: true,
            audio: false,
          });
        }
      }

      if (cameraSessionRef.current !== mySession) {
        mediaStream.getTracks().forEach((track) => track.stop());
        return;
      }

      streamRef.current = mediaStream;
      const video = videoRef.current;
      if (video) {
        video.srcObject = mediaStream;
        await video.play();
      }

      if (cameraSessionRef.current !== mySession) {
        mediaStream.getTracks().forEach((track) => track.stop());
        return;
      }

      setStreamActive(true);
      if (autoCaptureEnabledRef.current) {
        warmupUntilRef.current = Date.now() + AUTO_CAPTURE_WARMUP_MS;
        setWarmupSecondsLeft(Math.ceil(AUTO_CAPTURE_WARMUP_MS / 1000));
        setPhase("warming_up");
      } else {
        setPhase("manual_ready");
      }
    } catch (err) {
      if (cameraSessionRef.current !== mySession) return;
      const msg =
        err instanceof DOMException && err.name === "NotAllowedError"
          ? "Permiso de cámara denegado. Habilítalo o usa Cámara nativa / Galería abajo."
          : "No se pudo abrir la cámara en vivo. Usa Cámara nativa o Galería abajo.";
      setCameraError(msg);
      setPhase("unavailable");
    }
  }, [stopCamera]);

  useEffect(() => {
    if (autoStart || restartSignal > 0) {
      void startCamera();
    } else {
      stopCamera();
      setPhase("standby");
    }
    return () => {
      stopCamera();
    };
  }, [autoStart, restartSignal, startCamera, stopCamera]);

  useEffect(() => {
    if (!streamActive || captureLockRef.current) return;
    stableCyclesRef.current = 0;
    prevGrayRef.current = null;
    setStabilityProgress(0);
    if (autoCaptureEnabled) {
      warmupUntilRef.current = Date.now() + AUTO_CAPTURE_WARMUP_MS;
      setWarmupSecondsLeft(Math.ceil(AUTO_CAPTURE_WARMUP_MS / 1000));
      setPhase("warming_up");
    } else {
      warmupUntilRef.current = 0;
      setWarmupSecondsLeft(0);
      setPhase("manual_ready");
    }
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
        const prefix =
          assetType === "BROCHURE_FLYER"
            ? "flyer"
            : assetType === "FREE_PHOTO"
              ? "foto-libre"
              : "tarjeta";
        const file = await captureVideoFrameAsFile(video, captureCanvas, {
          fullFrame: assetType !== "BUSINESS_CARD",
          filenamePrefix: `${prefix}-${mode}`,
          jpegQuality: 0.95,
        });
        stopCamera();
        setPhase("captured");
        onCaptureFile(file, mode);
      } catch (err) {
        captureLockRef.current = false;
        setCameraError(
          err instanceof Error ? err.message : "No se pudo capturar el fotograma de la cámara."
        );
        setPhase(autoCaptureEnabledRef.current ? "searching" : "manual_ready");
      }
    },
    [assetType, disabled, onCaptureFile, stopCamera]
  );

  useEffect(() => {
    if (!streamActive || !autoCaptureEnabled || disabled) return;

    const timer = window.setInterval(() => {
      if (captureLockRef.current) return;

      const remainingMs = warmupUntilRef.current - Date.now();
      if (remainingMs > 0) {
        stableCyclesRef.current = 0;
        prevGrayRef.current = null;
        setStabilityProgress(0);
        setWarmupSecondsLeft(Math.ceil(remainingMs / 1000));
        setPhase("warming_up");
        return;
      }

      setWarmupSecondsLeft(0);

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
        stableCyclesRef.current = Math.max(0, stableCyclesRef.current - 2);
        const pct = Math.round(
          (stableCyclesRef.current / AUTO_CAPTURE_CONFIG.requiredStableCycles) * 100
        );
        setStabilityProgress(pct);
        setPhase(result.hasCardContent ? "adjusting" : "searching");
      }
    }, AUTO_CAPTURE_CONFIG.intervalMs);

    return () => window.clearInterval(timer);
  }, [streamActive, autoCaptureEnabled, disabled, executeCapture]);

  const guideLabel =
    assetType === "BROCHURE_FLYER"
      ? "volante o carta"
      : assetType === "FREE_PHOTO"
        ? "vitrina o producto"
        : "tarjeta";

  const guideFrameClass =
    assetType === "BROCHURE_FLYER"
      ? "w-[76%] max-w-[340px] aspect-[4/5]"
      : assetType === "FREE_PHOTO"
        ? "w-[90%] max-w-[460px] aspect-[4/3]"
        : "w-[86%] max-w-[440px] aspect-[3/2]";

  const statusConfig = (() => {
    switch (phase) {
      case "standby":
        return {
          badge: "Escáner en pausa",
          hint: `Presiona "Iniciar escáner" cuando tengas la ${guideLabel} frente a la cámara.`,
          borderClass: "border-white/50",
          badgeClass: "bg-slate-900/80 text-white",
        };
      case "initializing":
        return {
          badge: "Iniciando cámara...",
          hint: "Autoriza la cámara trasera para activar el escáner.",
          borderClass: "border-white/50",
          badgeClass: "bg-slate-900/80 text-white",
        };
      case "warming_up":
        return {
          badge: `Acomoda la ${guideLabel} (${warmupSecondsLeft || 1}s)`,
          hint: "Apunta con calma; la auto-captura se activa al terminar la cuenta.",
          borderClass: "border-sky-400",
          badgeClass: "bg-sky-500 text-slate-950",
        };
      case "searching":
        return {
          badge: `Buscando ${guideLabel}`,
          hint: `Encuadra la ${guideLabel} con buena luz — podrás revisarla antes de enviar.`,
          borderClass: "border-white/80",
          badgeClass: "bg-slate-900/85 text-white",
        };
      case "adjusting":
        return {
          badge: metrics && !metrics.isSharp ? "Enfocando..." : "Mantén el pulso quieto",
          hint:
            metrics && !metrics.isSharp
              ? "Acerca o aleja ligeramente hasta que se vea nítido."
              : "Detectado — sostén firme un segundo.",
          borderClass: "border-amber-400",
          badgeClass: "bg-amber-500 text-slate-950",
        };
      case "stabilizing":
        return {
          badge: `Estabilizando ${stabilityProgress}%`,
          hint: "¡Perfecto! Capturando vista previa para tu confirmación...",
          borderClass: "border-emerald-400",
          badgeClass: "bg-emerald-500 text-slate-950",
        };
      case "capturing":
        return {
          badge: "Capturando fotograma...",
          hint: "Congelando imagen HD para revisión...",
          borderClass: "border-emerald-300",
          badgeClass: "bg-indigo-600 text-white",
        };
      case "manual_ready":
        return {
          badge: "Modo captura manual",
          hint: "Encuadra y toca el botón Capturar cuando estés listo.",
          borderClass: "border-indigo-300",
          badgeClass: "bg-indigo-600 text-white",
        };
      case "captured":
        return {
          badge: "Fotograma capturado",
          hint: "Revisa la imagen antes de enviarla al pipeline v2.",
          borderClass: "border-emerald-400",
          badgeClass: "bg-emerald-600 text-white",
        };
      case "unavailable":
      default:
        return {
          badge: "Cámara en vivo no disponible",
          hint: cameraError || "Usa la cámara nativa o elige una imagen de tu galería.",
          borderClass: "border-slate-500",
          badgeClass: "bg-amber-600 text-white",
        };
    }
  })();

  return (
    <section aria-label="Escáner automático en vivo" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-slate-200 bg-slate-50 px-3.5 py-2.5">
        <div className="flex items-center gap-2.5">
          <input
            id={toggleId}
            type="checkbox"
            checked={autoCaptureEnabled}
            disabled={disabled}
            onChange={(e) => onToggleAutoCapture(e.target.checked)}
            className="h-5 w-5 cursor-pointer accent-indigo-600"
          />
          <label htmlFor={toggleId} className="cursor-pointer select-none leading-tight">
            <span className="block text-xs font-bold text-slate-900">
              {autoCaptureEnabled ? "Auto-captura activada" : "Captura manual"}
            </span>
            <span className="block text-[11px] text-slate-500">
              {autoCaptureEnabled
                ? "Espera 2.5 s para encuadrar y luego dispara al estabilizar"
                : "Disparo manual con el botón de obturador"}
            </span>
          </label>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={disabled}
            onClick={onOpenNativeCamera}
            className="inline-flex min-h-[38px] items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-bold text-slate-700 hover:bg-slate-100 disabled:opacity-50"
          >
            <Camera className="h-3.5 w-3.5 text-indigo-600" aria-hidden="true" />
            <span className="hidden sm:inline">Cámara nativa</span>
          </button>
          <button
            type="button"
            disabled={disabled}
            onClick={onOpenGallery}
            className="inline-flex min-h-[38px] items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-bold text-slate-700 hover:bg-slate-100 disabled:opacity-50"
          >
            <ImagePlus className="h-3.5 w-3.5 text-indigo-600" aria-hidden="true" />
            Galería
          </button>
        </div>
      </div>

      <canvas ref={workCanvasRef} className="hidden" aria-hidden="true" />
      <canvas ref={captureCanvasRef} className="hidden" aria-hidden="true" />

      {phase === "standby" ? (
        <div className="rounded-2xl border-2 border-dashed border-indigo-200 bg-indigo-50/40 p-6 text-center space-y-4">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-indigo-100 text-indigo-700">
            <ScanLine className="h-6 w-6" aria-hidden="true" />
          </div>
          <div className="space-y-1">
            <p className="text-sm font-bold text-slate-900">
              Escáner en pausa — listo cuando tú lo estés
            </p>
            <p className="text-xs text-slate-600">
              Prepara tu {guideLabel} y pulsa el botón para encender la cámara trasera. Ninguna foto
              se enviará sin tu confirmación.
            </p>
          </div>
          <div className="flex flex-col gap-2.5 sm:flex-row sm:justify-center">
            <button
              type="button"
              disabled={disabled}
              onClick={() => void startCamera()}
              className="inline-flex min-h-[48px] items-center justify-center gap-2 rounded-2xl bg-indigo-600 px-6 py-3 text-sm font-bold text-white shadow hover:bg-indigo-700 disabled:opacity-50"
            >
              <Play className="h-4 w-4" aria-hidden="true" />
              Iniciar escáner
            </button>
            <button
              type="button"
              disabled={disabled}
              onClick={onOpenNativeCamera}
              className="inline-flex min-h-[48px] items-center justify-center gap-1.5 rounded-2xl border border-slate-300 bg-white px-4 py-2.5 text-xs font-bold text-slate-700 hover:bg-slate-100 disabled:opacity-50"
            >
              <Camera className="h-4 w-4 text-indigo-600" aria-hidden="true" />
              Cámara nativa
            </button>
            <button
              type="button"
              disabled={disabled}
              onClick={onOpenGallery}
              className="inline-flex min-h-[48px] items-center justify-center gap-1.5 rounded-2xl border border-slate-300 bg-white px-4 py-2.5 text-xs font-bold text-slate-700 hover:bg-slate-100 disabled:opacity-50"
            >
              <ImagePlus className="h-4 w-4 text-indigo-600" aria-hidden="true" />
              Galería
            </button>
          </div>
        </div>
      ) : phase === "unavailable" ? (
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
              onClick={() => void startCamera()}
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

            {phase === "initializing" && (
              <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-slate-950/80 text-white">
                <Loader2 className="h-7 w-7 animate-spin text-indigo-400" aria-hidden="true" />
                <span className="text-xs font-semibold">Activando cámara trasera...</span>
              </div>
            )}

            {streamActive && (
              <div className="pointer-events-none absolute inset-0 flex items-center justify-center p-5">
                <div
                  className={`relative rounded-2xl border-2 transition-colors duration-200 ${guideFrameClass} ${statusConfig.borderClass}`}
                  style={{
                    boxShadow: "0 0 0 9999px rgba(15, 23, 42, 0.56)",
                  }}
                >
                  <span className="absolute -left-0.5 -top-0.5 h-6 w-6 rounded-tl-2xl border-l-4 border-t-4 border-current" />
                  <span className="absolute -right-0.5 -top-0.5 h-6 w-6 rounded-tr-2xl border-r-4 border-t-4 border-current" />
                  <span className="absolute -bottom-0.5 -left-0.5 h-6 w-6 rounded-bl-2xl border-b-4 border-l-4 border-current" />
                  <span className="absolute -bottom-0.5 -right-0.5 h-6 w-6 rounded-br-2xl border-b-4 border-r-4 border-current" />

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

          <div className="flex flex-wrap items-center justify-between gap-2 bg-slate-900 px-4 py-3 text-xs text-slate-200">
            <div className="min-w-0 flex-1">
              <p className="truncate font-medium text-white">{statusConfig.hint}</p>
              {autoCaptureEnabled && metrics && streamActive && phase !== "warming_up" && (
                <div className="mt-1 flex flex-wrap items-center gap-2 text-[10px] text-slate-400">
                  <span className={metrics.hasCardContent ? "text-emerald-400" : "text-slate-400"}>
                    • Activo: {metrics.hasCardContent ? "OK" : "Buscando"}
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

            <div className="flex shrink-0 items-center gap-2">
              <button
                type="button"
                disabled={disabled}
                onClick={handlePauseScanner}
                className="inline-flex min-h-[44px] items-center gap-1.5 rounded-xl border border-rose-400/40 bg-rose-500/20 px-3 py-2 text-xs font-bold text-rose-100 hover:bg-rose-500/30 disabled:opacity-50"
              >
                <Square className="h-3.5 w-3.5" aria-hidden="true" />
                Detener
              </button>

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
                      Capturar
                    </>
                  )}
                </button>
              )}
            </div>
          </div>
        </div>
      )}
    </section>
  );
}