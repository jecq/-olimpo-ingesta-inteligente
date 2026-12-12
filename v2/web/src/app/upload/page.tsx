"use client";

import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowRight,
  Camera,
  CheckCircle2,
  FileSpreadsheet,
  FolderOpen,
  ImagePlus,
  Loader2,
  RefreshCw,
  Send,
  Square,
  UploadCloud,
  X,
} from "lucide-react";
import { LiveCardAutoCapture } from "@/components/LiveCardAutoCapture";
import {
  commitIntakeJob,
  getIntakeJobStatus,
  requestPresign,
  uploadBinaryToR2WithProgress,
} from "@/lib/api";
import { loadGoogleSession, type GoogleSession } from "@/lib/auth";
import type { AssetType, IntakeMachineState, JobStatusResponse } from "@/types/v2";

const ASSET_OPTIONS: { value: AssetType; label: string; accept: string; hint: string }[] = [
  {
    value: "BUSINESS_CARD",
    label: "Tarjeta de Negocio (H / V / Cuadrada)",
    accept: "image/jpeg,image/png,image/webp",
    hint: "Escáner en vivo con revisión previa + rectificación adaptativa.",
  },
  {
    value: "BROCHURE_FLYER",
    label: "Volante / Flyer / Carta",
    accept: "image/jpeg,image/png,image/webp",
    hint: "Captura preservando márgenes y bloques informativos.",
  },
  {
    value: "FREE_PHOTO",
    label: "Foto Libre (Vitrina / Producto / Local)",
    accept: "image/jpeg,image/png,image/webp",
    hint: "Captura sin homografía forzada; extrae comercio y SKUs.",
  },
  {
    value: "CATALOG_FILE",
    label: "Catálogo (.xlsx, .csv, .pdf)",
    accept:
      ".xlsx,.xls,.csv,.pdf,text/csv,application/pdf,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    hint: "Parser tabular directo sin OpenCV (hasta 25 MB).",
  },
];

function isAbortError(err: unknown): boolean {
  return (
    (err instanceof DOMException && err.name === "AbortError") ||
    (err instanceof Error && err.name === "AbortError")
  );
}

function sleepWithAbort(ms: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal.aborted) {
      reject(new DOMException("Operación cancelada.", "AbortError"));
      return;
    }
    const onAbort = () => {
      window.clearTimeout(timer);
      reject(new DOMException("Operación cancelada.", "AbortError"));
    };
    const timer = window.setTimeout(() => {
      signal.removeEventListener("abort", onAbort);
      resolve();
    }, ms);
    signal.addEventListener("abort", onAbort, { once: true });
  });
}

export default function UploadV2Page() {
  const router = useRouter();
  const [session, setSession] = useState<GoogleSession | null>(null);
  const [authChecked, setAuthChecked] = useState(false);

  const [assetType, setAssetType] = useState<AssetType>("BUSINESS_CARD");
  const [zoneId, setZoneId] = useState("LIM-SURCO");
  const [autoCaptureEnabled, setAutoCaptureEnabled] = useState(true);
  const [shouldAutoStartScanner, setShouldAutoStartScanner] = useState(false);
  const [scannerRestartSignal, setScannerRestartSignal] = useState(0);

  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [captureLabel, setCaptureLabel] = useState<string | null>(null);
  const [idempotencyKey, setIdempotencyKey] = useState<string>("");

  const [machineState, setMachineState] = useState<IntakeMachineState>("IDLE");
  const [uploadProgress, setUploadProgress] = useState<number>(0);
  const [jobResult, setJobResult] = useState<JobStatusResponse | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [infoNotice, setInfoNotice] = useState<string | null>(null);

  const galleryInputRef = useRef<HTMLInputElement | null>(null);
  const nativeCameraInputRef = useRef<HTMLInputElement | null>(null);
  const abortControllerRef = useRef<AbortController | null>(null);
  const runIdRef = useRef(0);

  const fileInputId = useId();
  const cameraInputId = useId();
  const zoneInputId = useId();

  useEffect(() => {
    const active = loadGoogleSession();
    if (!active) {
      router.replace("/login");
      return;
    }
    setSession(active);
    setAuthChecked(true);
  }, [router]);

  useEffect(() => {
    return () => {
      abortControllerRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    return () => {
      if (previewUrl) {
        URL.revokeObjectURL(previewUrl);
      }
    };
  }, [previewUrl]);

  const currentAssetMeta = useMemo(
    () => ASSET_OPTIONS.find((o) => o.value === assetType) || ASSET_OPTIONS[0],
    [assetType]
  );

  const isBusy =
    machineState === "REQUESTING_PRESIGN" ||
    machineState === "UPLOADING_R2" ||
    machineState === "COMMITTING" ||
    machineState === "PROCESSING_ASYNC";

  const isPendingConfirmation = Boolean(file) && machineState === "IDLE";

  const pollUntilComplete = useCallback(
    async (
      idToken: string,
      jobId: string,
      signal: AbortSignal,
      activeRunId: number
    ): Promise<void> => {
      const maxPolls = 45;
      for (let i = 0; i < maxPolls; i++) {
        if (signal.aborted || runIdRef.current !== activeRunId) return;

        const statusResp = await getIntakeJobStatus(idToken, jobId, signal);
        if (signal.aborted || runIdRef.current !== activeRunId) return;

        setJobResult(statusResp);

        if (statusResp.status === "COMPLETED" || statusResp.status === "PENDING_LABS") {
          setMachineState("READY_CARD");
          return;
        }
        if (
          statusResp.status === "REJECTED_OUT_OF_SCOPE" ||
          statusResp.status === "REJECTED_UNREADABLE" ||
          statusResp.status === "REJECTED" ||
          statusResp.status === "FAILED"
        ) {
          setMachineState("REJECTED_FEEDBACK");
          setErrorMessage(
            statusResp.rejection_reason ||
              "El archivo fue rechazado en el triaje clínico. Intenta con otra captura."
          );
          return;
        }
        await sleepWithAbort(1500, signal);
      }
      if (signal.aborted || runIdRef.current !== activeRunId) return;
      setMachineState("REJECTED_FEEDBACK");
      setErrorMessage("El worker sigue procesando. Consulta el estado luego desde tu CMS.");
    },
    []
  );

  const processUpload = useCallback(
    async (targetFile: File, activeIdemKey: string) => {
      const activeSession = session || loadGoogleSession();
      if (!activeSession) {
        router.push("/login");
        return;
      }

      abortControllerRef.current?.abort();
      const controller = new AbortController();
      abortControllerRef.current = controller;
      const currentRunId = runIdRef.current + 1;
      runIdRef.current = currentRunId;

      setErrorMessage(null);
      setInfoNotice(null);
      setJobResult(null);
      setUploadProgress(0);

      try {
        setMachineState("REQUESTING_PRESIGN");
        const presign = await requestPresign(
          activeSession.idToken,
          {
            asset_type: assetType,
            mime_type: targetFile.type || "application/octet-stream",
            size_bytes: targetFile.size,
            zone_id: zoneId.trim() || undefined,
          },
          controller.signal
        );
        if (controller.signal.aborted || runIdRef.current !== currentRunId) return;

        setMachineState("UPLOADING_R2");
        await uploadBinaryToR2WithProgress(
          presign.upload_url,
          targetFile,
          setUploadProgress,
          controller.signal
        );
        if (controller.signal.aborted || runIdRef.current !== currentRunId) return;

        setMachineState("COMMITTING");
        const committed = await commitIntakeJob(
          activeSession.idToken,
          activeIdemKey,
          {
            job_id: presign.job_id,
            object_key: presign.object_key,
            asset_type: assetType,
            zone_id: zoneId.trim() || undefined,
          },
          controller.signal
        );
        if (controller.signal.aborted || runIdRef.current !== currentRunId) return;

        setMachineState("PROCESSING_ASYNC");
        await pollUntilComplete(
          activeSession.idToken,
          committed.job_id,
          controller.signal,
          currentRunId
        );
      } catch (err) {
        if (isAbortError(err) || controller.signal.aborted || runIdRef.current !== currentRunId) {
          return;
        }
        setMachineState("REJECTED_FEEDBACK");
        setErrorMessage(
          err instanceof Error ? err.message : "Error inesperado en el flujo de ingesta v2."
        );
      } finally {
        if (abortControllerRef.current === controller) {
          abortControllerRef.current = null;
        }
      }
    },
    [assetType, pollUntilComplete, router, session, zoneId]
  );

  const handleCapturedOrSelectedFile = useCallback(
    (nextFile: File | null | undefined, sourceLabel: string) => {
      if (!nextFile) return;

      abortControllerRef.current?.abort();
      abortControllerRef.current = null;
      runIdRef.current += 1;

      const nextPreview = nextFile.type.startsWith("image/") ? URL.createObjectURL(nextFile) : null;
      const newKey = `web-${crypto.randomUUID()}`;

      setFile(nextFile);
      setPreviewUrl(nextPreview);
      setCaptureLabel(sourceLabel);
      setIdempotencyKey(newKey);
      setJobResult(null);
      setErrorMessage(null);
      setInfoNotice(null);
      setUploadProgress(0);
      setMachineState("IDLE");
    },
    []
  );

  const handleResetToScanner = useCallback((autoOpenCamera: boolean, notice?: string) => {
    abortControllerRef.current?.abort();
    abortControllerRef.current = null;
    runIdRef.current += 1;

    setFile(null);
    setPreviewUrl(null);
    setCaptureLabel(null);
    setJobResult(null);
    setErrorMessage(null);
    setInfoNotice(notice ?? null);
    setUploadProgress(0);
    setMachineState("IDLE");
    setIdempotencyKey("");
    setShouldAutoStartScanner(autoOpenCamera);
    if (autoOpenCamera) {
      setScannerRestartSignal((prev) => prev + 1);
    }
  }, []);

  if (!authChecked) {
    return (
      <div className="mx-auto flex max-w-xl items-center justify-center gap-2 py-24 text-sm text-slate-500">
        <Loader2 className="h-5 w-5 animate-spin text-indigo-600" aria-hidden="true" />
        Verificando sesión Google...
      </div>
    );
  }

  const createdSlug = jobResult?.result_payload?.smart_card_contract?.slug;

  return (
    <div className="mx-auto max-w-2xl px-4 py-6 space-y-5">
      <div className="space-y-1">
        <span className="inline-flex items-center gap-1.5 rounded-full bg-indigo-50 px-3 py-1 text-xs font-bold text-indigo-700">
          Escáner en Vivo + Directo a R2 · Asíncrono 202
        </span>
        <h1 className="text-2xl font-extrabold text-slate-900">Escanear Activo Comercial</h1>
        <p className="text-sm text-slate-600">
          Inicia el escáner cuando estés apuntando al activo, revisa la vista previa y confirma el
          envío al pipeline v2.
        </p>
      </div>

      {/* Inputs ocultos de respaldo (galería y cámara nativa) */}
      <input
        ref={galleryInputRef}
        id={fileInputId}
        name="asset_file"
        type="file"
        accept={currentAssetMeta.accept}
        onChange={(e) => {
          handleCapturedOrSelectedFile(e.target.files?.[0], "Archivo seleccionado");
          e.currentTarget.value = "";
        }}
        className="sr-only"
      />
      <input
        ref={nativeCameraInputRef}
        id={cameraInputId}
        name="asset_camera"
        type="file"
        accept="image/*"
        capture="environment"
        onChange={(e) => {
          handleCapturedOrSelectedFile(e.target.files?.[0], "Foto cámara nativa");
          e.currentTarget.value = "";
        }}
        className="sr-only"
      />

      <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-sm space-y-5">
        {infoNotice && (
          <div
            role="status"
            className="flex items-center justify-between gap-2 rounded-2xl border border-sky-200 bg-sky-50 px-4 py-3 text-xs font-semibold text-sky-900"
          >
            <span>{infoNotice}</span>
            <button
              type="button"
              onClick={() => setInfoNotice(null)}
              aria-label="Cerrar aviso"
              className="rounded-lg p-1 text-sky-700 hover:bg-sky-100"
            >
              <X className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </div>
        )}

        <fieldset className="space-y-2">
          <legend className="text-xs font-bold uppercase tracking-wide text-slate-600">
            1. Tipo de Activo Comercial
          </legend>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            {ASSET_OPTIONS.map((opt) => {
              const checked = assetType === opt.value;
              return (
                <label
                  key={opt.value}
                  className={`flex cursor-pointer items-start gap-2.5 rounded-2xl border p-3 text-xs transition ${
                    checked
                      ? "border-indigo-600 bg-indigo-50/70 text-indigo-950"
                      : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                  }`}
                >
                  <input
                    type="radio"
                    name="asset_type"
                    value={opt.value}
                    checked={checked}
                    disabled={isBusy}
                    onChange={() => {
                      setAssetType(opt.value);
                      handleResetToScanner(false);
                    }}
                    className="mt-0.5 accent-indigo-600"
                  />
                  <div>
                    <span className="block font-bold">{opt.label}</span>
                    <span className="block text-[11px] text-slate-500">{opt.hint}</span>
                  </div>
                </label>
              );
            })}
          </div>
        </fieldset>

        <div className="space-y-1.5">
          <label htmlFor={zoneInputId} className="block text-xs font-bold text-slate-700">
            Zona de Campo
          </label>
          <input
            id={zoneInputId}
            name="zone_id"
            type="text"
            value={zoneId}
            disabled={isBusy}
            onChange={(e) => setZoneId(e.target.value)}
            autoCorrect="off"
            spellCheck={false}
            className="min-h-[44px] w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
          />
        </div>

        {/* Paso 2: Escáner en vivo (para imágenes) o selector de catálogo */}
        <div className="space-y-3">
          <p className="block text-xs font-bold uppercase tracking-wide text-slate-600">
            2. Captura ({currentAssetMeta.label})
          </p>

          {assetType === "CATALOG_FILE" ? (
            <div className="space-y-3">
              <button
                type="button"
                disabled={isBusy}
                onClick={() => galleryInputRef.current?.click()}
                className="flex min-h-[52px] w-full items-center justify-center gap-2 rounded-2xl border border-dashed border-emerald-400 bg-emerald-50/70 px-4 py-3 text-xs font-bold text-emerald-900 hover:bg-emerald-100 disabled:opacity-50"
              >
                <FileSpreadsheet className="h-4 w-4 text-emerald-700" aria-hidden="true" />
                <span>
                  {file ? "Cambiar archivo Excel / CSV / PDF" : "Seleccionar Excel / CSV / PDF"}
                </span>
              </button>
              {file && (
                <div className="space-y-3 rounded-2xl border border-slate-200 bg-slate-50 p-4">
                  <div className="flex items-center justify-between text-xs text-slate-700">
                    <span className="inline-flex items-center gap-1.5 font-semibold truncate">
                      <FileSpreadsheet className="h-4 w-4 text-emerald-600" aria-hidden="true" />
                      {file.name}
                    </span>
                    <span className="shrink-0 text-[11px] text-slate-500">
                      {(file.size / 1024).toFixed(1)} KB
                    </span>
                  </div>
                  {isPendingConfirmation && (
                    <div className="flex flex-wrap gap-2">
                      <button
                        type="button"
                        onClick={() =>
                          void processUpload(file, idempotencyKey || `web-${crypto.randomUUID()}`)
                        }
                        className="inline-flex min-h-[46px] flex-1 items-center justify-center gap-2 rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-bold text-white shadow hover:bg-emerald-700"
                      >
                        <Send className="h-4 w-4" aria-hidden="true" />
                        Enviar catálogo a procesar
                      </button>
                      <button
                        type="button"
                        onClick={() => handleResetToScanner(false)}
                        className="inline-flex min-h-[46px] items-center justify-center gap-1.5 rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-xs font-bold text-slate-700 hover:bg-slate-100"
                      >
                        <X className="h-4 w-4" aria-hidden="true" />
                        Cancelar
                      </button>
                    </div>
                  )}
                </div>
              )}
            </div>
          ) : !file ? (
            <LiveCardAutoCapture
              assetType={assetType}
              autoCaptureEnabled={autoCaptureEnabled}
              onToggleAutoCapture={setAutoCaptureEnabled}
              disabled={isBusy}
              autoStart={shouldAutoStartScanner}
              restartSignal={scannerRestartSignal}
              onCaptureFile={(capturedFile, mode) =>
                handleCapturedOrSelectedFile(
                  capturedFile,
                  mode === "auto" ? "Capturada automáticamente" : "Captura manual"
                )
              }
              onOpenGallery={() => galleryInputRef.current?.click()}
              onOpenNativeCamera={() => nativeCameraInputRef.current?.click()}
            />
          ) : (
            <div className="space-y-3 rounded-2xl border border-slate-200 bg-slate-950 p-4 text-white">
              {previewUrl && (
                <img
                  src={previewUrl}
                  alt="Vista previa del activo capturado"
                  className="mx-auto max-h-72 w-auto rounded-xl object-contain"
                />
              )}

              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="inline-flex items-center gap-1.5 font-bold text-emerald-300">
                  <ImagePlus className="h-4 w-4" aria-hidden="true" />
                  {captureLabel || file.name} · {(file.size / 1024).toFixed(0)} KB
                </span>
                {isPendingConfirmation && (
                  <span className="rounded-full bg-amber-400/20 px-2.5 py-1 text-[11px] font-bold text-amber-200">
                    Pendiente de confirmación
                  </span>
                )}
              </div>

              {isPendingConfirmation ? (
                <div className="space-y-2.5 pt-1">
                  <p className="text-xs text-slate-300">
                    ¿La imagen se ve nítida y completa? Confirma para enviarla al motor v2 o repite
                    la foto.
                  </p>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    <button
                      type="button"
                      onClick={() =>
                        void processUpload(file, idempotencyKey || `web-${crypto.randomUUID()}`)
                      }
                      className="inline-flex min-h-[48px] items-center justify-center gap-2 rounded-xl bg-emerald-500 px-4 py-2.5 text-sm font-extrabold text-slate-950 shadow hover:bg-emerald-400"
                    >
                      <Send className="h-4 w-4" aria-hidden="true" />
                      Enviar a procesar
                    </button>
                    <button
                      type="button"
                      onClick={() => handleResetToScanner(true)}
                      className="inline-flex min-h-[48px] items-center justify-center gap-2 rounded-xl bg-white px-4 py-2.5 text-sm font-bold text-slate-900 hover:bg-slate-100"
                    >
                      <RefreshCw className="h-4 w-4" aria-hidden="true" />
                      Repetir foto
                    </button>
                  </div>
                  <div className="flex flex-wrap gap-2 pt-1">
                    <button
                      type="button"
                      onClick={() => handleResetToScanner(false)}
                      className="inline-flex min-h-[38px] items-center gap-1.5 rounded-xl border border-white/25 bg-white/10 px-3 py-1.5 text-xs font-bold text-white hover:bg-white/20"
                    >
                      <X className="h-3.5 w-3.5" aria-hidden="true" />
                      Cancelar
                    </button>
                    <button
                      type="button"
                      onClick={() => nativeCameraInputRef.current?.click()}
                      className="inline-flex min-h-[38px] items-center gap-1.5 rounded-xl border border-white/25 bg-white/10 px-3 py-1.5 text-xs font-bold text-white hover:bg-white/20"
                    >
                      <Camera className="h-3.5 w-3.5" aria-hidden="true" />
                      Cámara nativa
                    </button>
                    <button
                      type="button"
                      onClick={() => galleryInputRef.current?.click()}
                      className="inline-flex min-h-[38px] items-center gap-1.5 rounded-xl border border-white/25 bg-white/10 px-3 py-1.5 text-xs font-bold text-white hover:bg-white/20"
                    >
                      <FolderOpen className="h-3.5 w-3.5" aria-hidden="true" />
                      Otra de galería
                    </button>
                  </div>
                </div>
              ) : (
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() =>
                      handleResetToScanner(
                        true,
                        isBusy ? "Proceso detenido. Tu sesión Google sigue activa." : undefined
                      )
                    }
                    className="inline-flex min-h-[40px] items-center gap-1.5 rounded-xl bg-white px-3 py-1.5 text-xs font-bold text-slate-900 hover:bg-slate-100"
                  >
                    <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                    {isBusy ? "Detener y repetir" : "Escanear otra"}
                  </button>
                  <button
                    type="button"
                    disabled={isBusy}
                    onClick={() => nativeCameraInputRef.current?.click()}
                    className="inline-flex min-h-[40px] items-center gap-1.5 rounded-xl border border-white/25 bg-white/10 px-3 py-1.5 text-xs font-bold text-white hover:bg-white/20 disabled:opacity-50"
                  >
                    <Camera className="h-3.5 w-3.5" aria-hidden="true" />
                    Cámara nativa
                  </button>
                  <button
                    type="button"
                    disabled={isBusy}
                    onClick={() => galleryInputRef.current?.click()}
                    className="inline-flex min-h-[40px] items-center gap-1.5 rounded-xl border border-white/25 bg-white/10 px-3 py-1.5 text-xs font-bold text-white hover:bg-white/20 disabled:opacity-50"
                  >
                    <FolderOpen className="h-3.5 w-3.5" aria-hidden="true" />
                    Otra de galería
                  </button>
                </div>
              )}
            </div>
          )}
        </div>

        {machineState !== "IDLE" && (
          <div
            role="status"
            aria-live="polite"
            className="rounded-2xl border border-indigo-200 bg-indigo-50/70 p-4 space-y-3 text-xs"
          >
            <div className="flex items-center justify-between font-bold text-indigo-950">
              <span className="inline-flex items-center gap-1.5">
                {isBusy && <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />}
                Estado: {machineState}
              </span>
              <span>{uploadProgress}% R2</span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-indigo-100">
              <div
                className="h-full rounded-full bg-indigo-600 transition-all duration-300"
                style={{ width: `${uploadProgress}%` }}
              />
            </div>
            {idempotencyKey && (
              <p className="font-mono text-[11px] text-slate-600">
                Idempotency-Key: {idempotencyKey}
              </p>
            )}
            {isBusy && (
              <button
                type="button"
                onClick={() =>
                  handleResetToScanner(
                    false,
                    "Proceso detenido y reiniciado. Tu sesión Google sigue activa."
                  )
                }
                className="inline-flex min-h-[44px] w-full items-center justify-center gap-2 rounded-xl bg-rose-600 px-4 py-2.5 text-xs font-bold text-white shadow hover:bg-rose-700"
              >
                <Square className="h-3.5 w-3.5" aria-hidden="true" />
                Detener y cancelar proceso
              </button>
            )}
          </div>
        )}

        {errorMessage && (
          <div
            role="alert"
            className="flex items-start gap-2.5 rounded-2xl border border-rose-200 bg-rose-50 p-4 text-xs text-rose-900"
          >
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" aria-hidden="true" />
            <div className="space-y-1">
              <p className="font-bold">
                {machineState === "REJECTED_FEEDBACK"
                  ? `Insumo rechazado (${jobResult?.status || "ERROR"})`
                  : "Acción requerida"}
              </p>
              <p>{errorMessage}</p>
            </div>
          </div>
        )}

        {machineState === "REJECTED_FEEDBACK" && file && (
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            <button
              type="button"
              disabled={isBusy}
              onClick={() =>
                void processUpload(file, idempotencyKey || `web-${crypto.randomUUID()}`)
              }
              className="inline-flex min-h-[48px] items-center justify-center gap-2 rounded-2xl bg-indigo-600 px-4 py-3 text-sm font-bold text-white shadow hover:bg-indigo-700 disabled:opacity-50"
            >
              <UploadCloud className="h-4 w-4" aria-hidden="true" />
              Reintentar envío
            </button>
            <button
              type="button"
              onClick={() => handleResetToScanner(false)}
              className="inline-flex min-h-[48px] items-center justify-center gap-2 rounded-2xl border border-slate-300 bg-white px-4 py-3 text-sm font-bold text-slate-800 hover:bg-slate-50"
            >
              <RefreshCw className="h-4 w-4" aria-hidden="true" />
              Nueva captura
            </button>
          </div>
        )}

        {machineState === "READY_CARD" && jobResult && (
          <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-4 space-y-3 text-xs text-emerald-950">
            <div className="flex items-center gap-2 font-bold">
              <CheckCircle2 className="h-4 w-4 text-emerald-600" aria-hidden="true" />
              <span>
                Tarjeta Digital lista ({jobResult.status}) · Score:{" "}
                {jobResult.diagnostic_audit?.automation_score ??
                  jobResult.result_payload?.smart_card_contract?.diagnostic_summary
                    .automation_score ??
                  0}
                /100
              </span>
            </div>
            <div className="flex flex-wrap gap-2">
              {createdSlug && (
                <Link
                  href={`/c/${createdSlug}`}
                  className="inline-flex min-h-[40px] items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 font-bold text-white hover:bg-emerald-700"
                >
                  Ver Tarjeta Pública
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Link>
              )}
              <Link
                href="/cms"
                className="inline-flex min-h-[40px] items-center gap-1.5 rounded-xl border border-emerald-300 bg-white px-4 py-2 font-bold text-emerald-900 hover:bg-emerald-100"
              >
                Abrir en CMS Dueño
              </Link>
              <button
                type="button"
                onClick={() => handleResetToScanner(false)}
                className="inline-flex min-h-[40px] items-center gap-1.5 rounded-xl border border-emerald-300 bg-white px-4 py-2 font-bold text-emerald-900 hover:bg-emerald-100"
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                Escanear otra tarjeta
              </button>
            </div>
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3 text-xs font-semibold text-slate-500">
          <Link href="/" className="hover:text-indigo-700">
            ← Volver al inicio
          </Link>
          <Link href="/cms" className="hover:text-indigo-700">
            Ir a CMS Dueño →
          </Link>
        </div>
      </div>
    </div>
  );
}