"use client";

import { useEffect, useId, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import Script from "next/script";
import { AlertCircle, CheckCircle2, KeyRound, Loader2, Lock, RefreshCw } from "lucide-react";
import {
  getGoogleClientId,
  loadGoogleSession,
  saveGoogleSession,
} from "@/lib/auth";

declare global {
  interface Window {
    google?: {
      accounts: {
        id: {
          initialize: (cfg: {
            client_id: string;
            callback: (resp: { credential?: string }) => void;
          }) => void;
          renderButton: (el: HTMLElement, options: Record<string, unknown>) => void;
        };
      };
    };
  }
}

export default function LoginPage() {
  const router = useRouter();
  const googleBtnRef = useRef<HTMLDivElement | null>(null);
  const clientId = getGoogleClientId();

  const [gsiReady, setGsiReady] = useState(false);
  const [gsiError, setGsiError] = useState<string | null>(null);
  const [manualToken, setManualToken] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [activeEmail, setActiveEmail] = useState<string | null>(null);
  const manualTokenId = useId();
  const helpId = useId();

  useEffect(() => {
    const existing = loadGoogleSession();
    if (existing) {
      setActiveEmail(existing.email);
    }
  }, []);

  useEffect(() => {
    if (!clientId) return;
    if (window.google?.accounts?.id) {
      setGsiReady(true);
      return;
    }

    const startedAt = Date.now();
    const timer = window.setInterval(() => {
      if (window.google?.accounts?.id) {
        setGsiReady(true);
        setGsiError(null);
        window.clearInterval(timer);
        return;
      }
      if (Date.now() - startedAt >= 8000) {
        window.clearInterval(timer);
        setGsiError(
          "No pudimos cargar el botón oficial de Google (conexión lenta o bloqueador activo)."
        );
      }
    }, 150);

    return () => window.clearInterval(timer);
  }, [clientId]);

  useEffect(() => {
    if (!gsiReady || !clientId || !googleBtnRef.current || !window.google?.accounts?.id) {
      return;
    }
    const parentWidth = googleBtnRef.current.parentElement?.clientWidth;
    const buttonWidth = Math.min(320, Math.max(220, Math.floor(parentWidth || 280)));

    window.google.accounts.id.initialize({
      client_id: clientId,
      callback: (response) => {
        if (!response.credential) {
          setError("Google no devolvió un ID Token válido.");
          return;
        }
        saveGoogleSession(response.credential);
        window.dispatchEvent(new Event("olimpo-auth-changed"));
        router.push("/upload");
      },
    });
    googleBtnRef.current.innerHTML = "";
    window.google.accounts.id.renderButton(googleBtnRef.current, {
      theme: "outline",
      size: "large",
      width: buttonWidth,
      text: "continue_with",
    });
  }, [clientId, gsiReady, router]);

  const handleManualTokenSubmit = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setError(null);
    const trimmed = manualToken.trim();
    if (trimmed.split(".").length !== 3) {
      setError("Ingresa un Google ID Token (JWT RS256 de 3 segmentos) válido.");
      return;
    }
    saveGoogleSession(trimmed);
    window.dispatchEvent(new Event("olimpo-auth-changed"));
    router.push("/upload");
  };

  return (
    <div className="mx-auto max-w-md px-4 py-10 space-y-6">
      {clientId && (
        <Script
          src="https://accounts.google.com/gsi/client"
          strategy="afterInteractive"
          onReady={() => {
            if (window.google?.accounts?.id) {
              setGsiReady(true);
              setGsiError(null);
            }
          }}
          onLoad={() => {
            if (window.google?.accounts?.id) {
              setGsiReady(true);
              setGsiError(null);
            }
          }}
          onError={() => {
            setGsiError(
              "No pudimos cargar el script de Google Sign-In. Revisa tu red o desactiva bloqueadores."
            );
          }}
        />
      )}

      <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm space-y-5">
        <div className="space-y-1.5 text-center">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-700">
            <Lock className="h-6 w-6" aria-hidden="true" />
          </div>
          <h1 className="text-2xl font-extrabold text-slate-900">Acceso Zero-Trust v2</h1>
          <p className="text-xs text-slate-600">
            Inicia sesión con tu cuenta Google corporativa o de comerciante autorizado.
          </p>
        </div>

        {activeEmail && (
          <div className="flex items-center gap-2 rounded-2xl border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-900">
            <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" aria-hidden="true" />
            <span>
              Sesión activa como <strong>{activeEmail}</strong>.
            </span>
          </div>
        )}

        {clientId ? (
          <div className="flex w-full flex-col items-center gap-3">
            {!gsiReady && !gsiError && (
              <div className="flex min-h-[44px] w-full items-center justify-center gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-medium text-slate-600">
                <Loader2 className="h-4 w-4 animate-spin text-indigo-600" aria-hidden="true" />
                <span>Cargando botón de Google...</span>
              </div>
            )}
            {gsiError && (
              <div
                role="alert"
                className="w-full space-y-2 rounded-2xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900"
              >
                <p>{gsiError}</p>
                <button
                  type="button"
                  onClick={() => window.location.reload()}
                  className="inline-flex min-h-[40px] items-center gap-1.5 rounded-xl border border-amber-300 bg-white px-3 py-1.5 text-xs font-bold text-amber-900 hover:bg-amber-100"
                >
                  <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                  Recargar página
                </button>
              </div>
            )}
            <div ref={googleBtnRef} className="flex min-h-[44px] w-full justify-center" />
          </div>
        ) : (
          <div className="rounded-2xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
            <code>NEXT_PUBLIC_GOOGLE_CLIENT_ID</code> no configurado en este entorno estático. Puedes
            pegar un Google ID Token emitido para pruebas QA abajo.
          </div>
        )}

        <details className="border-t border-slate-100 pt-4">
          <summary className="flex min-h-[44px] cursor-pointer items-center justify-between text-xs font-semibold text-slate-500 hover:text-slate-700">
            <span>Modo QA: pegar Google ID Token manualmente</span>
          </summary>
          <form onSubmit={handleManualTokenSubmit} className="mt-3 space-y-3">
            <div className="space-y-1.5">
              <label htmlFor={manualTokenId} className="block text-xs font-bold text-slate-700">
                Token Bearer Google (OAuth 2.0 / QA)
              </label>
              <textarea
                id={manualTokenId}
                name="google_id_token"
                rows={3}
                value={manualToken}
                onChange={(e) => setManualToken(e.target.value)}
                aria-describedby={helpId}
                autoCorrect="off"
                autoCapitalize="none"
                spellCheck={false}
                placeholder="eyJhbGciOiJSUzI1NiIs..."
                className="w-full rounded-xl border border-slate-300 px-3 py-2 font-mono text-xs text-slate-800 focus-visible:outline-indigo-600"
              />
              <p id={helpId} className="text-[11px] text-slate-500">
                Se almacena únicamente en <code>sessionStorage</code> del navegador y se envía como{" "}
                <code>Authorization: Bearer</code> al API v2.
              </p>
            </div>

            {error && (
              <div
                role="alert"
                className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800"
              >
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" aria-hidden="true" />
                <span>{error}</span>
              </div>
            )}

            <button
              type="submit"
              className="inline-flex min-h-[48px] w-full items-center justify-center gap-2 rounded-2xl bg-indigo-600 px-4 py-3 text-sm font-bold text-white shadow hover:bg-indigo-700"
            >
              <KeyRound className="h-4 w-4" aria-hidden="true" />
              Continuar con Token Google
            </button>
          </form>
        </details>
      </div>
    </div>
  );
}
