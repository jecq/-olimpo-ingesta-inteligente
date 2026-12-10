"use client";

import { useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import {
  AlertCircle,
  BadgeCheck,
  Briefcase,
  Loader2,
  MapPin,
  MessageCircle,
  Package,
} from "lucide-react";
import { formatPen, getPublicSmartCard } from "@/lib/api";
import type { SmartCardContract } from "@/types/v2";

function resolveSlug(paramSlug?: string): string {
  if (typeof window !== "undefined") {
    const match = window.location.pathname.match(/^\/c\/([^/?#]+)/);
    if (match && match[1] && match[1] !== "_") {
      return decodeURIComponent(match[1]);
    }
    const qsSlug = new URLSearchParams(window.location.search).get("slug")?.trim();
    if (qsSlug) return qsSlug;
  }
  return paramSlug && paramSlug !== "_" ? paramSlug : "";
}

export function PublicCardView() {
  const params = useParams<{ slug?: string }>();
  const [slug, setSlug] = useState<string>("");
  const [card, setCard] = useState<SmartCardContract | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const resolved = resolveSlug(typeof params?.slug === "string" ? params.slug : undefined);
    setSlug(resolved);
    if (!resolved) {
      setLoading(false);
      setError("Slug de Tarjeta Inteligente ausente.");
      return;
    }

    let cancelled = false;
    setLoading(true);
    setError(null);
    getPublicSmartCard(resolved)
      .then((data) => {
        if (!cancelled) setCard(data);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "No se encontró la tarjeta solicitada.");
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [params?.slug]);

  const whatsappDigits = useMemo(
    () => (card?.merchant.whatsapp_e164 || "").replace(/\D+/g, ""),
    [card?.merchant.whatsapp_e164]
  );

  if (loading) {
    return (
      <div className="mx-auto flex max-w-xl flex-col items-center gap-3 px-4 py-24 text-center">
        <Loader2 className="h-8 w-8 animate-spin text-indigo-600" aria-hidden="true" />
        <p className="text-sm font-semibold text-slate-600">Cargando Tarjeta Inteligente...</p>
      </div>
    );
  }

  if (error || !card) {
    return (
      <div className="mx-auto max-w-md px-4 py-16">
        <div
          role="alert"
          className="rounded-3xl border border-rose-200 bg-white p-6 text-center shadow-sm space-y-3"
        >
          <AlertCircle className="mx-auto h-10 w-10 text-rose-500" aria-hidden="true" />
          <h1 className="text-lg font-extrabold text-slate-900">Tarjeta no disponible</h1>
          <p className="text-xs text-slate-600">{error || `Slug "${slug}" no publicado.`}</p>
          <Link
            href="/"
            className="inline-flex min-h-[44px] items-center rounded-xl bg-indigo-600 px-4 py-2 text-xs font-bold text-white"
          >
            Volver al inicio
          </Link>
        </div>
      </div>
    );
  }

  const visibleItems = card.items.filter((i) => i.available !== false);

  return (
    <div className="mx-auto max-w-4xl px-4 py-6 space-y-6">
      <section className="overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-sm">
        <div className="grid grid-cols-1 md:grid-cols-2">
          <div className="flex items-center justify-center bg-slate-900 p-4 min-h-[240px]">
            <img
              src={card.media.card_image_url}
              alt={`Tarjeta de ${card.merchant.name}`}
              className="object-contain h-auto w-auto max-h-80 max-w-full rounded-xl"
            />
          </div>

          <div className="flex flex-col justify-between p-6 space-y-4">
            <div className="space-y-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="inline-flex items-center gap-1 rounded-full bg-indigo-50 px-2.5 py-1 text-[11px] font-bold text-indigo-700">
                  <BadgeCheck className="h-3.5 w-3.5" aria-hidden="true" />
                  {card.target_vertical}
                </span>
                <span className="rounded-full bg-slate-100 px-2.5 py-1 text-[11px] font-semibold text-slate-600">
                  {card.media.asset_format}
                </span>
              </div>

              <h1 className="text-2xl font-extrabold text-slate-900">{card.merchant.name}</h1>
              {card.merchant.category && (
                <p className="text-sm font-medium text-slate-600">{card.merchant.category}</p>
              )}
              {card.merchant.location_label && (
                <p className="inline-flex items-center gap-1.5 text-xs text-slate-500">
                  <MapPin className="h-3.5 w-3.5 text-amber-600" aria-hidden="true" />
                  {card.merchant.location_label}
                </p>
              )}
            </div>

            <div className="pt-2">
              <a
                href={`https://wa.me/${whatsappDigits}?text=${encodeURIComponent(
                  `Hola ${card.merchant.name}, vi su Tarjeta Inteligente (${card.slug}) y quiero consultar.`
                )}`}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex min-h-[48px] w-full items-center justify-center gap-2 rounded-2xl bg-emerald-600 px-5 py-3 text-sm font-bold text-white shadow hover:bg-emerald-700"
              >
                <MessageCircle className="h-4 w-4" aria-hidden="true" />
                Pedir por WhatsApp ({card.merchant.whatsapp_e164})
              </a>
            </div>
          </div>
        </div>
      </section>

      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-extrabold text-slate-900">Catálogo y Servicios</h2>
          <span className="text-xs font-semibold text-slate-500">{visibleItems.length} ítems</span>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {visibleItems.map((item) => (
            <article
              key={item.sku}
              className="flex flex-col justify-between overflow-hidden rounded-2xl border border-slate-200 bg-white p-4 shadow-sm space-y-3"
            >
              {item.image_url ? (
                <div className="flex h-44 w-full items-center justify-center rounded-xl bg-slate-100 p-2">
                  <img
                    src={item.image_url}
                    alt={item.title}
                    className="object-contain h-auto w-auto max-h-full max-w-full rounded-lg"
                  />
                </div>
              ) : (
                <div className="flex items-center gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-[11px] font-semibold text-slate-600">
                  {item.kind === "SERVICE" ? (
                    <Briefcase className="h-4 w-4 text-indigo-600" aria-hidden="true" />
                  ) : (
                    <Package className="h-4 w-4 text-indigo-600" aria-hidden="true" />
                  )}
                  <span>{item.kind === "SERVICE" ? "Servicio Comercial" : "Ítem de Catálogo"}</span>
                </div>
              )}

              <div className="space-y-1">
                <p className="text-[11px] font-mono text-slate-400">{item.sku}</p>
                <h3 className="text-sm font-bold text-slate-900">{item.title}</h3>
                <p className="text-base font-extrabold text-indigo-700">
                  {formatPen(item.price_pen)}
                </p>
              </div>

              <a
                href={`https://wa.me/${whatsappDigits}?text=${encodeURIComponent(
                  `Hola ${card.merchant.name}, deseo pedir: ${item.title} (${item.sku}) - ${formatPen(
                    item.price_pen
                  )}.`
                )}`}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex min-h-[42px] items-center justify-center gap-1.5 rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs font-bold text-emerald-800 hover:bg-emerald-100"
              >
                <MessageCircle className="h-3.5 w-3.5" aria-hidden="true" />
                Consultar / Pedir
              </a>
            </article>
          ))}
        </div>
      </section>
    </div>
  );
}
