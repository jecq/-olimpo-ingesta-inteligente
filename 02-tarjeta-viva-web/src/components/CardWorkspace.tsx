"use client";

import { useState } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  Briefcase,
  Building2,
  Globe,
  Mail,
  MapPin,
  MessageCircle,
  Phone,
  ShoppingBag,
  Sparkles,
} from "lucide-react";
import { InteractiveCardCanvas } from "@/components/InteractiveCardCanvas";
import { QuickBuyModal } from "@/components/QuickBuyModal";
import { SellerPanel } from "@/components/SellerPanel";
import { formatPen, resolveMediaUrl } from "@/lib/api";
import type { CardIngestionResponse, ProductDetected } from "@/types/ingestion";

interface CardWorkspaceProps {
  card: CardIngestionResponse;
}

export function CardWorkspace({ card }: CardWorkspaceProps) {
  const [activeTab, setActiveTab] = useState<"card" | "seller">("card");
  const [selectedProduct, setSelectedProduct] = useState<ProductDetected | null>(null);

  const { merchant_profile: merchant, classification, products_detected: products } = card;

  const waDigits = (merchant.whatsapp || merchant.phone || "").replace(/\D+/g, "");
  const waHref = waDigits
    ? `https://wa.me/${waDigits.startsWith("51") ? waDigits : `51${waDigits}`}?text=${encodeURIComponent(
        `Hola ${merchant.commercial_name}, los contacto desde su Tarjeta Viva en eOlimpo.`
      )}`
    : null;

  const telHref = merchant.phone
    ? `tel:${merchant.phone.replace(/[^\d+]/g, "")}`
    : null;

  const mapsHref = merchant.address
    ? `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(merchant.address)}`
    : null;

  const webHref = merchant.website
    ? /^https?:\/\//i.test(merchant.website)
      ? merchant.website
      : `https://${merchant.website}`
    : null;

  return (
    <div className="mx-auto max-w-5xl px-4 py-6 space-y-6">
      {/* Encabezado de navegación y ficha rápida */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          href="/"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-indigo-700"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Volver al inicio
        </Link>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="rounded-full bg-indigo-100 px-3 py-1 font-bold text-indigo-800">
            {classification.target_saas}
          </span>
          {card.capture_metadata.zone && (
            <span className="rounded-full bg-slate-200/80 px-2.5 py-1 font-medium text-slate-700">
              Zona: {card.capture_metadata.zone}
            </span>
          )}
          <span className="rounded-full bg-slate-100 px-2.5 py-1 font-mono text-[11px] text-slate-500">
            {card.extraction_engine}
          </span>
        </div>
      </div>

      {/* Header del Comercio */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h1 className="text-2xl font-extrabold tracking-tight text-slate-900">
              {merchant.commercial_name}
            </h1>
            {merchant.tagline && (
              <p className="mt-0.5 text-sm text-slate-600">{merchant.tagline}</p>
            )}
            <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-500">
              {merchant.legal_name && (
                <span className="inline-flex items-center gap-1">
                  <Building2 className="h-3.5 w-3.5" aria-hidden="true" />
                  {merchant.legal_name}
                </span>
              )}
              {merchant.ruc && <span className="font-mono">RUC: {merchant.ruc}</span>}
              <span>
                {classification.category} · {classification.subcategory}
              </span>
            </div>
          </div>

          {/* Selector de Vista: Tarjeta Viva vs Panel de Vendedor */}
          <div
            role="tablist"
            aria-label="Cambiar vista de tarjeta"
            className="grid grid-cols-2 rounded-xl bg-slate-100 p-1 sm:w-auto"
          >
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "card"}
              onClick={() => setActiveTab("card")}
              className={`inline-flex min-h-[42px] items-center justify-center gap-1.5 rounded-lg px-4 py-2 text-xs font-bold transition ${
                activeTab === "card"
                  ? "bg-white text-indigo-700 shadow-sm"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              Tarjeta Viva
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "seller"}
              onClick={() => setActiveTab("seller")}
              className={`inline-flex min-h-[42px] items-center justify-center gap-1.5 rounded-lg px-4 py-2 text-xs font-bold transition ${
                activeTab === "seller"
                  ? "bg-white text-indigo-700 shadow-sm"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <Briefcase className="h-3.5 w-3.5" aria-hidden="true" />
              Panel Vendedor
              {card.digital_gaps_audit.missing_assets.length > 0 && (
                <span className="ml-0.5 rounded-full bg-rose-100 px-1.5 py-0.5 text-[10px] font-bold text-rose-700">
                  {card.digital_gaps_audit.missing_assets.length}
                </span>
              )}
            </button>
          </div>
        </div>
      </div>

      {activeTab === "card" ? (
        <div className="space-y-6">
          {/* Capa interactiva de la Tarjeta Viva */}
          <InteractiveCardCanvas
            cardImageUrl={card.card_image_url}
            commercialName={merchant.commercial_name}
            hotspots={card.interactive_hotspots}
            products={products}
            perspectiveCorrected={card.vision_info.perspective_corrected}
            rotationAppliedDegrees={card.vision_info.rotation_applied_degrees}
            rectifiedWidth={card.vision_info.rectified_width}
            rectifiedHeight={card.vision_info.rectified_height}
            enhancementsApplied={card.vision_info.enhancements_applied}
            onSelectProduct={setSelectedProduct}
          />

          {/* Barra de acciones directas 1-tap */}
          <section aria-label="Acciones de contacto directo" className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
            {waHref && (
              <a
                href={waHref}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex min-h-[48px] items-center justify-center gap-2 rounded-xl bg-emerald-600 px-3 py-2.5 text-sm font-bold text-white shadow-sm transition hover:bg-emerald-700"
              >
                <MessageCircle className="h-4 w-4" aria-hidden="true" />
                WhatsApp
              </a>
            )}
            {telHref && (
              <a
                href={telHref}
                className="inline-flex min-h-[48px] items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm font-semibold text-slate-800 shadow-sm transition hover:bg-slate-50"
              >
                <Phone className="h-4 w-4 text-blue-600" aria-hidden="true" />
                Llamar
              </a>
            )}
            {mapsHref && (
              <a
                href={mapsHref}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex min-h-[48px] items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm font-semibold text-slate-800 shadow-sm transition hover:bg-slate-50"
              >
                <MapPin className="h-4 w-4 text-amber-600" aria-hidden="true" />
                Ubicación
              </a>
            )}
            {merchant.email && (
              <a
                href={`mailto:${merchant.email}`}
                className="inline-flex min-h-[48px] items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm font-semibold text-slate-800 shadow-sm transition hover:bg-slate-50"
              >
                <Mail className="h-4 w-4 text-slate-600" aria-hidden="true" />
                Correo
              </a>
            )}
            {webHref && (
              <a
                href={webHref}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex min-h-[48px] items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm font-semibold text-slate-800 shadow-sm transition hover:bg-slate-50"
              >
                <Globe className="h-4 w-4 text-cyan-600" aria-hidden="true" />
                Sitio Web
              </a>
            )}
          </section>

          {/* Mini-Tienda generada automáticamente con recortes SKU */}
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="flex items-center gap-2 text-lg font-bold text-slate-900">
                  <ShoppingBag className="h-5 w-5 text-indigo-600" aria-hidden="true" />
                  Mini-Tienda Instantánea
                </h2>
                <p className="text-xs text-slate-500">
                  SKUs recortados automáticamente desde la tarjeta · Pago rápido Yape / Plin /
                  Tarjeta
                </p>
              </div>
              <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-700">
                {products.length} {products.length === 1 ? "producto" : "productos"}
              </span>
            </div>

            {products.length === 0 ? (
              <div className="rounded-xl border border-dashed border-slate-300 bg-slate-50 p-6 text-center text-sm text-slate-500">
                No se detectaron imágenes individuales de productos en esta tarjeta. Puedes usar el
                Panel de Vendedor para cotizar la creación de su catálogo virtual.
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {products.map((prod) => (
                  <article
                    key={prod.id}
                    className="flex flex-col overflow-hidden rounded-2xl border border-slate-200 bg-slate-50/60 transition hover:border-indigo-300 hover:shadow-md"
                  >
                    <div className="relative flex aspect-[4/3] w-full items-center justify-center overflow-hidden bg-slate-100/80 p-3">
                      {prod.crop_url ? (
                        <img
                          src={resolveMediaUrl(prod.crop_url)}
                          alt={prod.name}
                          loading="lazy"
                          decoding="async"
                          className="max-h-full max-w-full h-auto w-auto rounded-lg object-contain shadow-sm"
                        />
                      ) : (
                        <div className="flex h-full w-full items-center justify-center bg-indigo-50 text-indigo-400">
                          <ShoppingBag className="h-10 w-10" aria-hidden="true" />
                        </div>
                      )}
                      <span className="absolute left-2.5 top-2.5 rounded-full bg-slate-900/80 px-2.5 py-0.5 text-[10px] font-mono font-semibold text-white">
                        {prod.sku_code}
                      </span>
                    </div>

                    <div className="flex flex-1 flex-col p-4">
                      <h3 className="text-sm font-bold text-slate-900">{prod.name}</h3>
                      {prod.description && (
                        <p className="mt-1 line-clamp-2 text-xs text-slate-600">
                          {prod.description}
                        </p>
                      )}
                      <div className="mt-auto flex items-center justify-between gap-2 pt-3">
                        <div>
                          <span className="text-base font-extrabold text-indigo-700">
                            {formatPen(prod.price_pen)}
                          </span>
                          {prod.price_estimated && (
                            <span className="block text-[10px] text-amber-700">Precio sugerido</span>
                          )}
                        </div>
                        <button
                          type="button"
                          onClick={() => setSelectedProduct(prod)}
                          className="inline-flex min-h-[42px] items-center gap-1.5 rounded-xl bg-indigo-600 px-3.5 py-2 text-xs font-bold text-white shadow-sm transition hover:bg-indigo-700"
                        >
                          <ShoppingBag className="h-3.5 w-3.5" aria-hidden="true" />
                          Comprar
                        </button>
                      </div>
                    </div>
                  </article>
                ))}
              </div>
            )}
          </section>
        </div>
      ) : (
        <SellerPanel card={card} />
      )}

      {/* Modal nativo de Compra Rápida */}
      <QuickBuyModal
        product={selectedProduct}
        merchant={merchant}
        onClose={() => setSelectedProduct(null)}
      />
    </div>
  );
}
