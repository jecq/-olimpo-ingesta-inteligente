export interface GoogleSession {
  idToken: string;
  email: string;
  name?: string;
  expiresAtMs?: number;
}

const SESSION_STORAGE_KEY = "olimpo_v2_google_session";

function decodeJwtPayload(token: string): Record<string, unknown> | null {
  try {
    const parts = token.split(".");
    if (parts.length !== 3) return null;
    const base64 = parts[1].replace(/-/g, "+").replace(/_/g, "/");
    const padded = base64 + "=".repeat((4 - (base64.length % 4)) % 4);
    const json = atob(padded);
    return JSON.parse(json) as Record<string, unknown>;
  } catch {
    return null;
  }
}

export function saveGoogleSession(idToken: string): GoogleSession {
  const claims = decodeJwtPayload(idToken) || {};
  const expSec = typeof claims.exp === "number" ? claims.exp : undefined;
  const session: GoogleSession = {
    idToken: idToken.trim(),
    email: typeof claims.email === "string" ? claims.email : "usuario@eolimpo.pe",
    name: typeof claims.name === "string" ? claims.name : undefined,
    expiresAtMs: expSec ? expSec * 1000 : undefined,
  };
  if (typeof window !== "undefined") {
    window.sessionStorage.setItem(SESSION_STORAGE_KEY, JSON.stringify(session));
  }
  return session;
}

export function loadGoogleSession(): GoogleSession | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.sessionStorage.getItem(SESSION_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as GoogleSession;
    if (!parsed?.idToken) return null;
    if (parsed.expiresAtMs && Date.now() >= parsed.expiresAtMs) {
      window.sessionStorage.removeItem(SESSION_STORAGE_KEY);
      return null;
    }
    return parsed;
  } catch {
    return null;
  }
}

export function clearGoogleSession(): void {
  if (typeof window !== "undefined") {
    window.sessionStorage.removeItem(SESSION_STORAGE_KEY);
  }
}

export function getGoogleClientId(): string {
  return (process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID || "").trim();
}
