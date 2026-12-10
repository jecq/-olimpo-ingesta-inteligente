import type {
  CardIngestionResponse,
  CardSummaryItem,
  ProvisionPreviewResponse,
} from "@/types/ingestion";

/**
 * URL pública del backend `01-ingesta-api` desplegado en producción (Render).
 * Configurada en Cloudflare Pages mediante `NEXT_PUBLIC_API_BASE_URL`.
 */
export const PUBLIC_API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_BASE_URL || "https://olimpo-ingesta-api.onrender.com"
).trim().replace(/\/+$/, "");

function requireApiBaseUrl(): string {
  if (!PUBLIC_API_BASE_URL) {
    throw new Error(
      "NEXT_PUBLIC_API_BASE_URL no está configurada. Define la URL HTTPS de Railway en Cloudflare Pages."
    );
  }
  return PUBLIC_API_BASE_URL;
}

export function resolveMediaUrl(relativeOrAbsolutePath?: string | null): string {
  if (!relativeOrAbsolutePath) return "";
  if (/^https?:\/\//i.test(relativeOrAbsolutePath)) {
    return relativeOrAbsolutePath;
  }
  const normalized = relativeOrAbsolutePath.startsWith("/")
    ? relativeOrAbsolutePath
    : `/${relativeOrAbsolutePath}`;
  return PUBLIC_API_BASE_URL ? `${PUBLIC_API_BASE_URL}${normalized}` : normalized;
}

export function formatPen(amount: number): string {
  return `S/ ${amount.toLocaleString("es-PE", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

async function parseErrorDetail(response: Response): Promise<string> {
  try {
    const body = await response.json();
    if (typeof body?.detail === "string") return body.detail;
    if (Array.isArray(body?.detail)) {
      return body.detail
        .map((d: { msg?: string }) => d.msg)
        .filter(Boolean)
        .join(", ");
    }
  } catch {
    // Fallback al texto de estado HTTP
  }
  return `Error HTTP ${response.status} (${response.statusText || "Solicitud fallida"})`;
}

export async function ingestCard(formData: FormData): Promise<CardIngestionResponse> {
  const res = await fetch(`${requireApiBaseUrl()}/api/v1/ingest/card`, {
    method: "POST",
    body: formData,
  });

  if (!res.ok) {
    throw new Error(await parseErrorDetail(res));
  }

  return res.json();
}

export async function getCard(ingestionId: string): Promise<CardIngestionResponse> {
  const res = await fetch(
    `${requireApiBaseUrl()}/api/v1/cards/${encodeURIComponent(ingestionId)}`,
    {
      cache: "no-store",
    }
  );

  if (!res.ok) {
    throw new Error(await parseErrorDetail(res));
  }

  return res.json();
}

export async function listCards(limit = 12): Promise<CardSummaryItem[]> {
  const res = await fetch(`${requireApiBaseUrl()}/api/v1/cards?limit=${limit}`, {
    cache: "no-store",
  });

  if (!res.ok) {
    throw new Error(await parseErrorDetail(res));
  }

  return res.json();
}

export async function getProvisionPreview(params: {
  ingestion_id: string;
  selected_quote_mode: "integral" | "modular";
  selected_asset_keys?: string[];
}): Promise<ProvisionPreviewResponse> {
  const res = await fetch(`${requireApiBaseUrl()}/api/v1/provision/preview`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(params),
  });

  if (!res.ok) {
    throw new Error(await parseErrorDetail(res));
  }

  return res.json();
}
