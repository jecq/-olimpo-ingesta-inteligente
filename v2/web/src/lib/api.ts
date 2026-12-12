import type {
  AssetType,
  CmsCardPatchRequest,
  CmsCardSummary,
  CmsPaymentItem,
  DiagnosticAudit,
  JobStatusResponse,
  SmartCardContract,
} from "@/types/v2";

export function getApiBaseUrl(): string {
  const configured = (process.env.NEXT_PUBLIC_API_BASE_URL || "").trim().replace(/\/+$/, "");
  if (!configured) {
    throw new Error(
      "NEXT_PUBLIC_API_BASE_URL no está configurada. Define la URL del API Gateway v2 antes de compilar."
    );
  }
  return configured;
}

export class ApiHttpError extends Error {
  status: number;
  code?: string;

  constructor(message: string, status: number, code?: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

async function parseError(resp: Response): Promise<ApiHttpError> {
  let msg = `Error HTTP ${resp.status}`;
  let code: string | undefined;
  try {
    const data = (await resp.json()) as {
      detail?: string | { status?: string; code?: string; message?: string };
    };
    if (typeof data.detail === "string") {
      msg = data.detail;
    } else if (data.detail && typeof data.detail === "object") {
      code = data.detail.status || data.detail.code;
      msg = data.detail.message || msg;
    }
  } catch {
    // mantener mensaje por defecto
  }
  return new ApiHttpError(msg, resp.status, code);
}

function authHeaders(idToken: string, extra?: Record<string, string>): Record<string, string> {
  return {
    Authorization: `Bearer ${idToken}`,
    ...extra,
  };
}

export async function requestPresign(
  idToken: string,
  payload: {
    asset_type: AssetType;
    mime_type: string;
    size_bytes: number;
    zone_id?: string;
  },
  signal?: AbortSignal
): Promise<{ job_id: string; upload_url: string; object_key: string; expires_in_seconds: number }> {
  const resp = await fetch(`${getApiBaseUrl()}/api/v2/intake/presign`, {
    method: "POST",
    headers: authHeaders(idToken, { "Content-Type": "application/json" }),
    body: JSON.stringify({
      asset_type: payload.asset_type,
      mime_type: payload.mime_type,
      size_bytes: payload.size_bytes,
      channel: "WEB_PORTAL",
      zone_id: payload.zone_id || undefined,
    }),
    signal,
  });
  if (!resp.ok) throw await parseError(resp);
  return (await resp.json()) as {
    job_id: string;
    upload_url: string;
    object_key: string;
    expires_in_seconds: number;
  };
}

export function uploadBinaryToR2WithProgress(
  uploadUrl: string,
  file: File,
  onProgress: (percent: number) => void,
  signal?: AbortSignal
): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException("Subida cancelada por el usuario.", "AbortError"));
      return;
    }

    const xhr = new XMLHttpRequest();
    const handleAbort = () => {
      xhr.abort();
    };
    const cleanup = () => {
      signal?.removeEventListener("abort", handleAbort);
    };

    signal?.addEventListener("abort", handleAbort, { once: true });

    xhr.open("PUT", uploadUrl, true);
    xhr.setRequestHeader("Content-Type", file.type || "application/octet-stream");
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && event.total > 0) {
        onProgress(Math.min(100, Math.round((event.loaded / event.total) * 100)));
      }
    };
    xhr.onload = () => {
      cleanup();
      if (xhr.status >= 200 && xhr.status < 300) {
        onProgress(100);
        resolve();
      } else {
        reject(new Error(`Fallo subiendo archivo directo a R2 (HTTP ${xhr.status}).`));
      }
    };
    xhr.onerror = () => {
      cleanup();
      reject(new Error("Error de red subiendo archivo directo a Cloudflare R2."));
    };
    xhr.onabort = () => {
      cleanup();
      reject(new DOMException("Subida cancelada por el usuario.", "AbortError"));
    };
    xhr.send(file);
  });
}

export async function commitIntakeJob(
  idToken: string,
  idempotencyKey: string,
  payload: {
    job_id: string;
    object_key: string;
    asset_type: AssetType;
    zone_id?: string;
  },
  signal?: AbortSignal
): Promise<{ job_id: string; status: string; queue: string; idempotency_key: string }> {
  const resp = await fetch(`${getApiBaseUrl()}/api/v2/intake/commit`, {
    method: "POST",
    headers: authHeaders(idToken, {
      "Content-Type": "application/json",
      "Idempotency-Key": idempotencyKey,
    }),
    body: JSON.stringify(payload),
    signal,
  });
  if (!resp.ok) throw await parseError(resp);
  return (await resp.json()) as {
    job_id: string;
    status: string;
    queue: string;
    idempotency_key: string;
  };
}

export async function getIntakeJobStatus(
  idToken: string,
  jobId: string,
  signal?: AbortSignal
): Promise<JobStatusResponse> {
  const resp = await fetch(
    `${getApiBaseUrl()}/api/v2/intake/jobs/${encodeURIComponent(jobId)}`,
    {
      headers: authHeaders(idToken),
      signal,
    }
  );
  if (!resp.ok) throw await parseError(resp);
  return (await resp.json()) as JobStatusResponse;
}

export async function getPublicSmartCard(slug: string): Promise<SmartCardContract> {
  const resp = await fetch(`${getApiBaseUrl()}/api/v2/cards/${encodeURIComponent(slug)}`);
  if (!resp.ok) throw await parseError(resp);
  return (await resp.json()) as SmartCardContract;
}

export async function listCmsCards(idToken: string): Promise<CmsCardSummary[]> {
  const resp = await fetch(`${getApiBaseUrl()}/api/v2/cms/cards`, {
    headers: authHeaders(idToken),
  });
  if (!resp.ok) throw await parseError(resp);
  return (await resp.json()) as CmsCardSummary[];
}

export async function patchCmsCard(
  idToken: string,
  slug: string,
  payload: CmsCardPatchRequest
): Promise<SmartCardContract> {
  const resp = await fetch(`${getApiBaseUrl()}/api/v2/cms/cards/${encodeURIComponent(slug)}`, {
    method: "PATCH",
    headers: authHeaders(idToken, { "Content-Type": "application/json" }),
    body: JSON.stringify(payload),
  });
  if (!resp.ok) throw await parseError(resp);
  return (await resp.json()) as SmartCardContract;
}

export async function getCmsDiagnostic(idToken: string, slug: string): Promise<DiagnosticAudit> {
  const resp = await fetch(
    `${getApiBaseUrl()}/api/v2/cms/cards/${encodeURIComponent(slug)}/diagnostic`,
    {
      headers: authHeaders(idToken),
    }
  );
  if (!resp.ok) throw await parseError(resp);
  return (await resp.json()) as DiagnosticAudit;
}

export async function listCmsPayments(
  idToken: string,
  merchantId?: string
): Promise<CmsPaymentItem[]> {
  const qs = merchantId ? `?merchant_id=${encodeURIComponent(merchantId)}` : "";
  const resp = await fetch(`${getApiBaseUrl()}/api/v2/cms/payments${qs}`, {
    headers: authHeaders(idToken),
  });
  if (!resp.ok) throw await parseError(resp);
  return (await resp.json()) as CmsPaymentItem[];
}

export async function presignVoucherUpload(
  idToken: string,
  payload: { merchant_id: string; mime_type: string; size_bytes: number }
): Promise<{ upload_url: string; object_key: string; expires_in_seconds: number }> {
  const resp = await fetch(`${getApiBaseUrl()}/api/v2/payments/yape-plin/presign-voucher`, {
    method: "POST",
    headers: authHeaders(idToken, { "Content-Type": "application/json" }),
    body: JSON.stringify(payload),
  });
  if (!resp.ok) throw await parseError(resp);
  return (await resp.json()) as {
    upload_url: string;
    object_key: string;
    expires_in_seconds: number;
  };
}

export async function submitYapePlinVoucher(
  idToken: string,
  idempotencyKey: string,
  payload: {
    merchant_id: string;
    method: "YAPE" | "PLIN";
    amount_pen: number;
    operation_code: string;
    operation_minute_utc: string;
    receiver_identifier: string;
    voucher_object_key: string;
  }
): Promise<CmsPaymentItem> {
  const resp = await fetch(`${getApiBaseUrl()}/api/v2/payments/yape-plin/submit`, {
    method: "POST",
    headers: authHeaders(idToken, {
      "Content-Type": "application/json",
      "Idempotency-Key": idempotencyKey,
    }),
    body: JSON.stringify({ ...payload, currency: "PEN" }),
  });
  if (!resp.ok) throw await parseError(resp);
  return (await resp.json()) as CmsPaymentItem;
}

export async function verifyManualPayment(
  idToken: string,
  paymentId: string,
  auditNotes?: string
): Promise<CmsPaymentItem> {
  const resp = await fetch(
    `${getApiBaseUrl()}/api/v2/payments/${encodeURIComponent(paymentId)}/verify-manual`,
    {
      method: "POST",
      headers: authHeaders(idToken, { "Content-Type": "application/json" }),
      body: JSON.stringify({ audit_notes: auditNotes || undefined }),
    }
  );
  if (!resp.ok) throw await parseError(resp);
  return (await resp.json()) as CmsPaymentItem;
}

export function formatPen(amount: number | null | undefined): string {
  if (amount === null || amount === undefined || Number.isNaN(amount)) return "Consultar";
  return `S/ ${amount.toFixed(2)}`;
}