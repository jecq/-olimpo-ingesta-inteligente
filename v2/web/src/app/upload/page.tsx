"use client";

import { useEffect, useId, useMemo, useState } from "react";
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
  UploadCloud,
} from "lucide-react";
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
    hint: "Rectificación adaptativa respetando proporción natural.",
  },
  {
    value: "BROCHURE_FLYER",
    label: "Volante / Flyer / Carta",
    accept: "image/jpeg,image/png,image/webp",
    hint: "Preserva márgenes y bloques informativos completos.",
  },
  {
    value: "CATALOG_FILE",
    label: "Catálogo (.xlsx, .csv, .pdf)",
    accept: ".xlsx,.xls,.csv,.pdf,text/csv,application/pdf,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    hint: "Parser tabular directo sin consumo de OpenCV (hasta 25 MB).",
  },
  {
    value: "FREE_PHOTO",
    label: "Foto Libre (Vitrina / Producto / Local)",
    accept: "image/jpeg,image/png,image/webp",
    hint: "Sin homografía forzada; extracción directa de comercio y SKUs.",
  },
];

export default function UploadV2Page() {
  const router = useRouter();
  const [session, setSession] = useState<GoogleSession | null>(null);
  const [authChecked, setAuthChecked] = useState(false);

  const [assetType, setAssetType] = useState<AssetType>("BUSINESS_CARD");
  const [zoneId, setZoneId] = useState("LIM-SURCO");
  const [file, setFile] = useState<File | null>(null);
  const [idempotencyKey, setIdempotencyKey] = useState<string>("");

  const [machineState, setMachineState] = useState<IntakeMachineState>("IDLE");
  const [uploadProgress, setUploadProgress] = useState<number>(0);
  const [jobResult, setJobResult] = useState<JobStatusResponse | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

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

  const currentAssetMeta = useMemo(
    () => ASSET_OPTIONS.find((o) => o.value === assetType) || ASSET_OPTIONS[0],
    [assetType]
  );

  const handleSelectFile = (nextFile: File | null | undefined) => {
    if (!nextFile) return;
    setFile(nextFile);
    setJobResult(null);
    setErrorMessage(null);
    setUploadProgress(0);
    setMachineState("IDLE");
    setIdempotencyKey(`web-${crypto.randomUUID()}`);
  };

  const pollUntilComplete = async (idToken: string, jobId: string): Promise<void> => {
    const maxPolls = 45;
    for (let i = 0; i < maxPolls; i++) {
      const statusResp = await getIntakeJobStatus(idToken, jobId);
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
      await new Promise((r) => window.setTimeout(r, 1500));
    }
    setMachineState("REJECTED_FEEDBACK");
    setErrorMessage("El worker sigue procesando. Consulta el estado luego desde tu CMS.");
  };

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!session) {
      router.push("/login");
      return;
    }
    if (!file) {
      setErrorMessage("Selecciona una imagen o catálogo antes de continuar.");
      return;
    }

    const activeIdemKey = idempotencyKey || `web-${crypto.randomUUID()}`;
    if (!idempotencyKey) setIdempotencyKey(activeIdemKey);

    setErrorMessage(null);
    setUploadProgress(0);

    try {
      setMachineState("REQUESTING_PRESIGN");
      const presign = await requestPresign(session.idToken, {
        asset_type: assetType,
        mime_type: file.type || "application/octet-stream",
        size_bytes: file.size,
        zone_id: zoneId.trim() || undefined,
      });

      setMachineState("UPLOADING_R2");
      await uploadBinaryToR2WithProgress(presign.upload_url, file, setUploadProgress);

      setMachineState("COMMITTING");
      const committed = await commitIntakeJob(session.idToken, activeIdemKey, {
        job_id: presign.job_id,
        object_key: presign.object_key,
        asset_type: assetType,
        zone_id: zoneId.trim() || undefined,
      });

      setMachineState("PROCESSING_ASYNC");
      await pollUntilComplete(session.idToken, committed.job_id);
    } catch (err) {
      setMachineState("REJECTED_FEEDBACK");
      setErrorMessage(
        err instanceof Error ? err.message : "Error inesperado en el flujo de ingesta v2."
      );
    }
  };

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
    <div className="mx-auto max-w-2xl px-4 py-8 space-y-6">
      <div className="space-y-1">
        <span className="inline-flex items-center gap-1.5 rounded-full bg-indigo-50 px-3 py-1 text-xs font-bold text-indigo-700">
          Directo a Cloudflare R2 · Asíncrono 202
        </span>
        <h1 className="text-2xl font-extrabold text-slate-900">Nueva Ingesta Multi-Formato</h1>
        <p className="text-sm text-slate-600">
          Sube tarjetas, flyers, catálogos o fotos libres directamente al bucket privado{" "}
          <code>raw/*</code> sin saturar el API Gateway.
        </p>
      </div>

      <form
        onSubmit={handleSubmit}
        className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm space-y-5"
      >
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
                    onChange={() => {
                      setAssetType(opt.value);
                      setFile(null);
                      setMachineState("IDLE");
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
            onChange={(e) => setZoneId(e.target.value)}
            autoCorrect="off"
            spellCheck={false}
            className="min-h-[46px] w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
          />
        </div>

        <div className="space-y-2">
          <p className="block text-xs font-bold text-slate-700">
            2. Archivo o Foto ({currentAssetMeta.label})
          </p>

          {assetType !== "CATALOG_FILE" ? (
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <label
                htmlFor={cameraInputId}
                className="flex min-h-[48px] cursor-pointer items-center justify-center gap-2 rounded-2xl bg-indigo-600 px-4 py-3 text-xs font-bold text-white shadow-sm hover:bg-indigo-700"
              >
                <Camera className="h-4 w-4" aria-hidden="true" />
                <span>Tomar foto con cámara</span>
              </label>
              <input
                id={cameraInputId}
                name="asset_camera"
                type="file"
                accept="image/*"
                capture="environment"
                onChange={(e) => handleSelectFile(e.target.files?.[0])}
                className="sr-only"
              />

              <label
                htmlFor={fileInputId}
                className="flex min-h-[48px] cursor-pointer items-center justify-center gap-2 rounded-2xl border border-slate-300 bg-slate-50 px-4 py-3 text-xs font-bold text-slate-800 hover:bg-slate-100"
              >
                <FolderOpen className="h-4 w-4 text-indigo-600" aria-hidden="true" />
                <span>Elegir de galería / archivo</span>
              </label>
              <input
                id={fileInputId}
                name="asset_file"
                type="file"
                accept={currentAssetMeta.accept}
                onChange={(e) => handleSelectFile(e.target.files?.[0])}
                className="sr-only"
              />
            </div>
          ) : (
            <div>
              <label
                htmlFor={fileInputId}
                className="flex min-h-[48px] w-full cursor-pointer items-center justify-center gap-2 rounded-2xl border border-dashed border-emerald-400 bg-emerald-50/70 px-4 py-3 text-xs font-bold text-emerald-900 hover:bg-emerald-100"
              >
                <FileSpreadsheet className="h-4 w-4 text-emerald-700" aria-hidden="true" />
                <span>Seleccionar Excel / CSV / PDF</span>
              </label>
              <input
                id={fileInputId}
                name="asset_file"
                type="file"
                accept={currentAssetMeta.accept}
                onChange={(e) => handleSelectFile(e.target.files?.[0])}
                className="sr-only"
              />
            </div>
          )}

          {!file && (
            <p className="text-[11px] font-medium text-slate-500">
              Primero toma una foto o selecciona un archivo para habilitar el envío.
            </p>
          )}
          {file && (
            <div className="flex items-center justify-between rounded-xl bg-slate-100 px-3 py-2 text-xs text-slate-700">
              <span className="inline-flex items-center gap-1.5 font-semibold truncate">
                {assetType === "CATALOG_FILE" ? (
                  <FileSpreadsheet className="h-4 w-4 text-emerald-600" aria-hidden="true" />
                ) : (
                  <ImagePlus className="h-4 w-4 text-indigo-600" aria-hidden="true" />
                )}
                {file.name}
              </span>
              <span className="shrink-0 text-[11px] text-slate-500">
                {(file.size / 1024).toFixed(1)} KB
              </span>
            </div>
          )}
        </div>

        {machineState !== "IDLE" && (
          <div
            role="status"
            aria-live="polite"
            className="rounded-2xl border border-indigo-200 bg-indigo-50/70 p-4 space-y-2 text-xs"
          >
            <div className="flex items-center justify-between font-bold text-indigo-950">
              <span>Estado: {machineState}</span>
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
            </div>
          </div>
        )}

        <div className="flex flex-wrap gap-3">
          <button
            type="submit"
            disabled={
              !file ||
              machineState === "REQUESTING_PRESIGN" ||
              machineState === "UPLOADING_R2" ||
              machineState === "COMMITTING" ||
              machineState === "PROCESSING_ASYNC"
            }
            className="inline-flex min-h-[48px] flex-1 items-center justify-center gap-2 rounded-2xl bg-indigo-600 px-5 py-3 text-sm font-bold text-white shadow hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {machineState === "PROCESSING_ASYNC" || machineState === "UPLOADING_R2" ? (
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            ) : (
              <UploadCloud className="h-4 w-4" aria-hidden="true" />
            )}
            {machineState === "REJECTED_FEEDBACK"
              ? "Reintentar con mismo Idempotency-Key"
              : "Subir directo a R2 y Procesar"}
          </button>

          {machineState !== "IDLE" && (
            <button
              type="button"
              onClick={() => {
                setFile(null);
                setJobResult(null);
                setErrorMessage(null);
                setUploadProgress(0);
                setMachineState("IDLE");
                setIdempotencyKey("");
              }}
              className="inline-flex min-h-[48px] items-center gap-1.5 rounded-2xl border border-slate-200 bg-white px-4 py-3 text-xs font-bold text-slate-700 hover:bg-slate-50"
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              Limpiar
            </button>
          )}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3 text-xs font-semibold text-slate-500">
          <Link href="/" className="hover:text-indigo-700">
            ← Volver al inicio
          </Link>
          <Link href="/cms" className="hover:text-indigo-700">
            Ir a CMS Dueño →
          </Link>
        </div>
      </form>
    </div>
  );
}
