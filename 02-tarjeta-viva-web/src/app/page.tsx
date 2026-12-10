"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  ArrowRight,
  Camera,
  Loader2,
  MapPin,
  Package,
  RefreshCw,
  Sparkles,
} from "lucide-react";
import { listCards, resolveMediaUrl } from "@/lib/api";
import type { CardSummaryItem } from "@/types/ingestion";

export default function HomePage() {
  const [cards, setCards] = useState<CardSummaryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadRecentCards = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await listCards(12);
      setCards(data);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "No se pudo conectar con el servicio 01-ingesta-api configurado en NEXT_PUBLIC_API_BASE_URL."
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadRecentCards();
  }, []);

  return (
    <div className="mx-auto max-w-5xl px-4 py-8 space-y-8">
      {/* Hero móvil-first */}
      <section className="overflow-hidden rounded-3xl bg-gradient-to-br from-indigo-950 via-indigo-900 to-violet-900 p-6 text-white shadow-xl sm:p-10">
        <div className="max-w-2xl space-y-4">
          <span className="inline-flex items-center gap-1.5 rounded-full bg-white/15 px-3 py-1 text-xs font-semibold text-indigo-100 backdrop-blur-sm">
            <Sparkles className="h-3.5 w-3.5 text-amber-300" aria-hidden="true" />
            eOlimpo Enterprise · Ingesta Inteligente MVP
          </span>
          <h1 className="text-3xl font-extrabold tracking-tight sm:text-4xl">
            Convierte cualquier tarjeta física en una{" "}
            <span className="text-emerald-300">Tarjeta Viva</span> y Mini-Tienda en segundos
          </h1>
          <p className="text-sm leading-relaxed text-indigo-100/90 sm:text-base">
            Captura una foto desde campo: OpenCV rectifica la tarjeta, Gemini 2.5 Flash extrae
            contactos, hotspots clicables, SKUs recortados, enrutamiento al SaaS{" "}
            <strong className="text-white">Opti[NN]</strong> y auditoría de brechas digitales con
            cotización en Soles (PEN).
          </p>
          <div className="flex flex-wrap gap-3 pt-2">
            <Link
              href="/upload"
              className="inline-flex min-h-[50px] items-center gap-2 rounded-2xl bg-white px-6 py-3 text-sm font-bold text-indigo-900 shadow-md transition hover:bg-indigo-50"
            >
              <Camera className="h-4 w-4" aria-hidden="true" />
              Escanear o subir tarjeta
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
          </div>
        </div>
      </section>

      {/* Tarjetas recientes */}
      <section className="space-y-4">
        <div className="flex items-center justify-between gap-2">
          <div>
            <h2 className="text-lg font-bold text-slate-900">Tarjetas Vivas Recientes</h2>
            <p className="text-xs text-slate-500">
              Registros persistidos en 01-ingesta-api listos para explorar o cotizar
            </p>
          </div>
          <button
            type="button"
            onClick={loadRecentCards}
            className="inline-flex min-h-[38px] items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            Actualizar
          </button>
        </div>

        {loading ? (
          <div className="flex items-center justify-center gap-2 rounded-2xl border border-slate-200 bg-white p-10 text-sm text-slate-500">
            <Loader2 className="h-4 w-4 animate-spin text-indigo-600" aria-hidden="true" />
            Cargando tarjetas ingeridas...
          </div>
        ) : error ? (
          <div
            role="alert"
            className="flex flex-col items-start gap-3 rounded-2xl border border-amber-200 bg-amber-50 p-5 text-sm text-amber-900 sm:flex-row sm:items-center sm:justify-between"
          >
            <div className="flex items-start gap-2.5">
              <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" aria-hidden="true" />
              <div>
                <p className="font-bold">Backend no disponible todavía</p>
                <p className="text-xs text-amber-800">{error}</p>
              </div>
            </div>
            <button
              type="button"
              onClick={loadRecentCards}
              className="rounded-xl bg-amber-900 px-3.5 py-2 text-xs font-semibold text-white hover:bg-amber-800"
            >
              Reintentar
            </button>
          </div>
        ) : cards.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center space-y-3">
            <p className="text-base font-bold text-slate-800">Aún no hay tarjetas digitalizadas</p>
            <p className="text-sm text-slate-500">
              Sube o toma la foto de tu primera tarjeta de negocio para generar la Tarjeta Viva.
            </p>
            <Link
              href="/upload"
              className="inline-flex min-h-[46px] items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-bold text-white shadow-sm hover:bg-indigo-700"
            >
              <Camera className="h-4 w-4" aria-hidden="true" />
              Comenzar primera ingesta
            </Link>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {cards.map((card) => (
              <Link
                key={card.ingestion_id}
                href={`/card-view/?id=${encodeURIComponent(card.ingestion_id)}`}
                className="group flex flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm transition hover:border-indigo-300 hover:shadow-md"
              >
                <div className="relative aspect-[16/10] w-full overflow-hidden bg-slate-900">
                  <img
                    src={resolveMediaUrl(card.card_image_url)}
                    alt={`Tarjeta de ${card.commercial_name}`}
                    className="h-full w-full object-cover transition duration-300 group-hover:scale-[1.03]"
                  />
                  <span className="absolute right-2.5 top-2.5 rounded-full bg-indigo-600/95 px-2.5 py-0.5 text-[11px] font-bold text-white shadow">
                    {card.target_saas}
                  </span>
                </div>
                <div className="flex flex-1 flex-col p-4">
                  <h3 className="text-base font-bold text-slate-900 group-hover:text-indigo-700">
                    {card.commercial_name}
                  </h3>
                  <p className="mt-0.5 text-xs text-slate-500">{card.sector}</p>
                  <div className="mt-auto flex flex-wrap items-center gap-3 pt-3 text-[11px] font-medium text-slate-600">
                    {card.zone && (
                      <span className="inline-flex items-center gap-1">
                        <MapPin className="h-3.5 w-3.5 text-amber-600" aria-hidden="true" />
                        {card.zone}
                      </span>
                    )}
                    <span className="inline-flex items-center gap-1">
                      <Package className="h-3.5 w-3.5 text-indigo-600" aria-hidden="true" />
                      {card.products_count} SKUs
                    </span>
                    <span className="ml-auto font-bold text-rose-600">
                      {card.missing_assets_count} brechas
                    </span>
                  </div>
                </div>
              </Link>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
