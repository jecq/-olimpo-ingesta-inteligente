"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { AlertCircle, ArrowLeft, Loader2, RefreshCw } from "lucide-react";
import { CardWorkspace } from "@/components/CardWorkspace";
import { getCard } from "@/lib/api";
import type { CardIngestionResponse } from "@/types/ingestion";

function extractIdFromPathname(): string {
  if (typeof window === "undefined") return "";
  const match = window.location.pathname.match(/^\/card\/([^/?#]+)/);
  if (match && match[1]) {
    const decoded = decodeURIComponent(match[1]);
    if (decoded && decoded !== "_") return decoded;
  }
  const searchParams = new URLSearchParams(window.location.search);
  const queryId = (searchParams.get("id") || "").trim();
  return queryId && queryId !== "_" ? queryId : "";
}

export function CardDetailClient() {
  const params = useParams<{ id?: string }>();
  const paramId = typeof params?.id === "string" && params.id !== "_" ? params.id : "";
  const [ingestionId, setIngestionId] = useState<string>(paramId);

  const [card, setCard] = useState<CardIngestionResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const fromPath = extractIdFromPathname();
    const resolved = fromPath || paramId;
    setIngestionId(resolved);
    if (!resolved) {
      setLoading(false);
      setError("Identificador de tarjeta inválido o ausente en la URL.");
    }
  }, [paramId]);

  const fetchCard = useCallback(async () => {
    if (!ingestionId) return;
    setLoading(true);
    setError(null);
    try {
      const data = await getCard(ingestionId);
      setCard(data);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "No se pudo cargar la Tarjeta Viva solicitada."
      );
    } finally {
      setLoading(false);
    }
  }, [ingestionId]);

  useEffect(() => {
    if (ingestionId) {
      void fetchCard();
    }
  }, [ingestionId, fetchCard]);

  if (loading) {
    return (
      <div className="mx-auto flex max-w-xl flex-col items-center justify-center gap-3 px-4 py-24 text-center">
        <Loader2 className="h-8 w-8 animate-spin text-indigo-600" aria-hidden="true" />
        <p className="text-sm font-semibold text-slate-700">Cargando Tarjeta Viva...</p>
      </div>
    );
  }

  if (error || !card) {
    return (
      <div className="mx-auto max-w-lg px-4 py-16">
        <div
          role="alert"
          className="rounded-3xl border border-rose-200 bg-white p-6 text-center shadow-sm space-y-4"
        >
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-rose-100 text-rose-600">
            <AlertCircle className="h-6 w-6" aria-hidden="true" />
          </div>
          <div className="space-y-1">
            <h1 className="text-lg font-bold text-slate-900">No se encontró la tarjeta</h1>
            <p className="text-sm text-slate-600">
              {error || "Verifica el enlace e intenta de nuevo."}
            </p>
          </div>
          <div className="flex flex-wrap justify-center gap-2.5 pt-2">
            <button
              type="button"
              onClick={fetchCard}
              className="inline-flex min-h-[44px] items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-4 py-2 text-xs font-bold text-slate-700 hover:bg-slate-50"
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              Reintentar
            </button>
            <Link
              href="/upload"
              className="inline-flex min-h-[44px] items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-bold text-white hover:bg-indigo-700"
            >
              <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
              Subir nueva tarjeta
            </Link>
          </div>
        </div>
      </div>
    );
  }

  return <CardWorkspace card={card} />;
}
