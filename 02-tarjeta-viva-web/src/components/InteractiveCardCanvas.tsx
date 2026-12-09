"use client";

import { useMemo, useState } from "react";
import {
  Eye,
  EyeOff,
  Globe,
  Mail,
  MapPin,
  MessageCircle,
  Phone,
  QrCode,
  Share2,
  ShoppingBag,
} from "lucide-react";
import { resolveMediaUrl } from "@/lib/api";
import { computeHotspotBadgeLayout } from "@/lib/hotspotLayout";
import type { HotspotType, InteractiveHotspot, ProductDetected } from "@/types/ingestion";

interface InteractiveCardCanvasProps {
  cardImageUrl: string;
  commercialName: string;
  hotspots: InteractiveHotspot[];
  products: ProductDetected[];
  perspectiveCorrected: boolean;
  rotationAppliedDegrees?: number;
  rectifiedWidth?: number;
  rectifiedHeight?: number;
  enhancementsApplied?: string[];
  onSelectProduct: (product: ProductDetected) => void;
}

const HOTSPOT_STYLE: Record<
  HotspotType,
  { border: string; activeBorder: string; bg: string; badge: string; label: string }
> = {
  whatsapp: {
    border: "border-emerald-500/75 hover:border-emerald-400",
    activeBorder: "border-emerald-400 ring-2 ring-emerald-400/70 bg-emerald-500/20",
    bg: "bg-emerald-500/10 hover:bg-emerald-500/20",
    badge: "bg-emerald-600 hover:bg-emerald-500 text-white",
    label: "WhatsApp",
  },
  phone: {
    border: "border-blue-500/75 hover:border-blue-400",
    activeBorder: "border-blue-400 ring-2 ring-blue-400/70 bg-blue-500/20",
    bg: "bg-blue-500/10 hover:bg-blue-500/20",
    badge: "bg-blue-600 hover:bg-blue-500 text-white",
    label: "Llamar",
  },
  email: {
    border: "border-slate-500/75 hover:border-slate-400",
    activeBorder: "border-slate-300 ring-2 ring-slate-300/70 bg-slate-600/20",
    bg: "bg-slate-600/10 hover:bg-slate-600/20",
    badge: "bg-slate-700 hover:bg-slate-600 text-white",
    label: "Email",
  },
  web: {
    border: "border-cyan-500/75 hover:border-cyan-400",
    activeBorder: "border-cyan-400 ring-2 ring-cyan-400/70 bg-cyan-500/20",
    bg: "bg-cyan-500/10 hover:bg-cyan-500/20",
    badge: "bg-cyan-700 hover:bg-cyan-600 text-white",
    label: "Web",
  },
  social: {
    border: "border-fuchsia-500/75 hover:border-fuchsia-400",
    activeBorder: "border-fuchsia-400 ring-2 ring-fuchsia-400/70 bg-fuchsia-500/20",
    bg: "bg-fuchsia-500/10 hover:bg-fuchsia-500/20",
    badge: "bg-fuchsia-600 hover:bg-fuchsia-500 text-white",
    label: "Red",
  },
  qr: {
    border: "border-violet-500/75 hover:border-violet-400",
    activeBorder: "border-violet-400 ring-2 ring-violet-400/70 bg-violet-500/20",
    bg: "bg-violet-500/10 hover:bg-violet-500/20",
    badge: "bg-violet-600 hover:bg-violet-500 text-white",
    label: "QR",
  },
  location: {
    border: "border-amber-500/75 hover:border-amber-400",
    activeBorder: "border-amber-400 ring-2 ring-amber-400/70 bg-amber-500/20",
    bg: "bg-amber-500/10 hover:bg-amber-500/20",
    badge: "bg-amber-600 hover:bg-amber-500 text-white",
    label: "Mapa",
  },
  product: {
    border: "border-indigo-500/80 hover:border-indigo-400",
    activeBorder: "border-indigo-400 ring-2 ring-indigo-400/70 bg-indigo-500/20",
    bg: "bg-indigo-500/10 hover:bg-indigo-500/20",
    badge: "bg-indigo-600 hover:bg-indigo-500 text-white",
    label: "Comprar",
  },
};

function HotspotIcon({ type }: { type: HotspotType }) {
  const cls = "h-3 w-3 shrink-0";
  switch (type) {
    case "whatsapp":
      return <MessageCircle className={cls} aria-hidden="true" />;
    case "phone":
      return <Phone className={cls} aria-hidden="true" />;
    case "email":
      return <Mail className={cls} aria-hidden="true" />;
    case "web":
      return <Globe className={cls} aria-hidden="true" />;
    case "social":
      return <Share2 className={cls} aria-hidden="true" />;
    case "qr":
      return <QrCode className={cls} aria-hidden="true" />;
    case "location":
      return <MapPin className={cls} aria-hidden="true" />;
    case "product":
      return <ShoppingBag className={cls} aria-hidden="true" />;
  }
}

export function InteractiveCardCanvas({
  cardImageUrl,
  commercialName,
  hotspots,
  products,
  perspectiveCorrected,
  rotationAppliedDegrees = 0,
  rectifiedWidth,
  rectifiedHeight,
  enhancementsApplied = [],
  onSelectProduct,
}: InteractiveCardCanvasProps) {
  const [showOverlayGuides, setShowOverlayGuides] = useState(true);
  const [hoveredId, setHoveredId] = useState<string | null>(null);
  const [activeHint, setActiveHint] = useState<string | null>(null);

  const placedHotspots = useMemo(() => computeHotspotBadgeLayout(hotspots), [hotspots]);

  const findLinkedProduct = (hs: InteractiveHotspot): ProductDetected | undefined => {
    if (hs.product_id) {
      return products.find((p) => p.id === hs.product_id);
    }
    return products[0];
  };

  const statusLine = useMemo(() => {
    if (activeHint) return activeHint;
    const parts: string[] = [];
    if (perspectiveCorrected) {
      parts.push("Recorte y homografía OpenCV");
    } else {
      parts.push("Optimizada con OpenCV (CLAHE + nitidez)");
    }
    if (enhancementsApplied.includes("superres_fsrcnn_x2")) {
      parts.push("SuperRes FSRCNN x2");
    } else if (enhancementsApplied.includes("lanczos4_upscale")) {
      parts.push("HD Lanczos4");
    }
    if (rectifiedWidth && rectifiedHeight) {
      parts.push(`${rectifiedWidth}×${rectifiedHeight}px`);
    }
    if (rotationAppliedDegrees && rotationAppliedDegrees % 360 !== 0) {
      parts.push(`orientación corregida (${rotationAppliedDegrees}°)`);
    }
    return parts.join(" · ");
  }, [
    activeHint,
    enhancementsApplied,
    perspectiveCorrected,
    rectifiedHeight,
    rectifiedWidth,
    rotationAppliedDegrees,
  ]);

  return (
    <section aria-label="Tarjeta Viva Interactiva" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="inline-flex h-2.5 w-2.5 rounded-full bg-emerald-500" aria-hidden="true" />
          <p className="text-xs font-medium text-slate-600">
            Toca cualquier zona activa de la tarjeta ({hotspots.length} detectadas)
          </p>
        </div>

        <button
          type="button"
          onClick={() => setShowOverlayGuides((v) => !v)}
          aria-pressed={showOverlayGuides}
          className="inline-flex min-h-[36px] items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 shadow-sm hover:bg-slate-50"
        >
          {showOverlayGuides ? (
            <>
              <Eye className="h-3.5 w-3.5 text-indigo-600" aria-hidden="true" />
              Zonas visibles
            </>
          ) : (
            <>
              <EyeOff className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
              Zonas ocultas
            </>
          )}
        </button>
      </div>

      {/* Contenedor relativo exacto para mapear [ymin, xmin, ymax, xmax] (0..1000) */}
      <div className="relative overflow-hidden rounded-2xl border border-slate-200 bg-slate-950 shadow-lg">
        <div
          className="relative mx-auto w-full select-none"
          style={
            rectifiedWidth
              ? { maxWidth: `${rectifiedWidth}px` }
              : undefined
          }
        >
          <img
            src={resolveMediaUrl(cardImageUrl)}
            alt={`Tarjeta física rectificada de ${commercialName}`}
            width={rectifiedWidth}
            height={rectifiedHeight}
            loading="eager"
            decoding="sync"
            fetchPriority="high"
            className="block h-auto w-full object-contain"
          />

          {/* Capa 1: Zonas clicables transparentes exactas (sin texto encima que tape datos) */}
          <div className="absolute inset-0">
            {placedHotspots.map(({ hotspot: hs, zone }) => {
              const palette = HOTSPOT_STYLE[hs.type] || HOTSPOT_STYLE.web;
              const isHovered = hoveredId === hs.id;

              const zoneStyle = {
                top: `${zone.y.toFixed(2)}%`,
                left: `${zone.x.toFixed(2)}%`,
                width: `${zone.w.toFixed(2)}%`,
                height: `${zone.h.toFixed(2)}%`,
              };

              const zoneClass = `absolute rounded-md border-[1.5px] transition duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white ${
                isHovered
                  ? `${palette.activeBorder} z-20`
                  : showOverlayGuides
                    ? `${palette.border} ${palette.bg} z-10`
                    : "border-transparent bg-transparent hover:border-white/60 hover:bg-white/10 z-10"
              }`;

              const hintText =
                hs.type === "product"
                  ? `${hs.label} · Compra rápida disponible`
                  : `${hs.label}${hs.raw_value ? ` · ${hs.raw_value}` : ""}`;

              if (hs.type === "product") {
                const linkedProduct = findLinkedProduct(hs);
                return (
                  <button
                    key={`zone-${hs.id}`}
                    type="button"
                    style={zoneStyle}
                    title={`${hs.label} — Toca para compra rápida`}
                    aria-label={`Comprar ${hs.label}`}
                    onMouseEnter={() => {
                      setHoveredId(hs.id);
                      setActiveHint(hintText);
                    }}
                    onMouseLeave={() => {
                      setHoveredId(null);
                      setActiveHint(null);
                    }}
                    onFocus={() => {
                      setHoveredId(hs.id);
                      setActiveHint(hintText);
                    }}
                    onBlur={() => {
                      setHoveredId(null);
                      setActiveHint(null);
                    }}
                    onClick={() => {
                      if (linkedProduct) onSelectProduct(linkedProduct);
                    }}
                    className={`${zoneClass} cursor-pointer`}
                  />
                );
              }

              const isExternal = hs.action_url.startsWith("http");
              return (
                <a
                  key={`zone-${hs.id}`}
                  href={hs.action_url}
                  target={isExternal ? "_blank" : undefined}
                  rel={isExternal ? "noopener noreferrer" : undefined}
                  style={zoneStyle}
                  title={`${hs.label} (${hs.raw_value || hs.action_url})`}
                  aria-label={`${hs.label}: ${hs.raw_value || hs.type}`}
                  onMouseEnter={() => {
                    setHoveredId(hs.id);
                    setActiveHint(hintText);
                  }}
                  onMouseLeave={() => {
                    setHoveredId(null);
                    setActiveHint(null);
                  }}
                  onFocus={() => {
                    setHoveredId(hs.id);
                    setActiveHint(hintText);
                  }}
                  onBlur={() => {
                    setHoveredId(null);
                    setActiveHint(null);
                  }}
                  className={zoneClass}
                />
              );
            })}
          </div>

          {/* Capa 2: Etiquetas flotantes separadas sin colisión (perímetro escalonado / compactado) */}
          {showOverlayGuides && (
            <div className="pointer-events-none absolute inset-0">
              {placedHotspots.map(({ hotspot: hs, index, badge, compact }) => {
                const palette = HOTSPOT_STYLE[hs.type] || HOTSPOT_STYLE.web;
                const isHovered = hoveredId === hs.id;

                const badgeStyle = {
                  top: `${badge.y.toFixed(2)}%`,
                  left: `${badge.x.toFixed(2)}%`,
                };

                const badgeClass = `pointer-events-auto absolute inline-flex items-center gap-1 rounded-full shadow-md ring-1 ring-black/15 transition duration-150 ${
                  palette.badge
                } ${
                  compact
                    ? "px-1.5 py-0.5 text-[10px] font-bold"
                    : "px-2 py-0.5 text-[10px] font-bold"
                } ${isHovered ? "z-30 scale-110 ring-2 ring-white" : "z-20 opacity-95"}`;

                const badgeContent = (
                  <>
                    <HotspotIcon type={hs.type} />
                    {compact ? (
                      <span className="tabular-nums">{index}</span>
                    ) : (
                      <span className="max-w-[92px] truncate">{palette.label}</span>
                    )}
                  </>
                );

                const hintText =
                  hs.type === "product"
                    ? `${hs.label} · Compra rápida disponible`
                    : `${hs.label}${hs.raw_value ? ` · ${hs.raw_value}` : ""}`;

                if (hs.type === "product") {
                  const linkedProduct = findLinkedProduct(hs);
                  return (
                    <button
                      key={`badge-${hs.id}`}
                      type="button"
                      style={badgeStyle}
                      title={`${hs.label} — Toca para compra rápida`}
                      aria-label={`Comprar ${hs.label}`}
                      onMouseEnter={() => {
                        setHoveredId(hs.id);
                        setActiveHint(hintText);
                      }}
                      onMouseLeave={() => {
                        setHoveredId(null);
                        setActiveHint(null);
                      }}
                      onClick={() => {
                        if (linkedProduct) onSelectProduct(linkedProduct);
                      }}
                      className={`${badgeClass} cursor-pointer`}
                    >
                      {badgeContent}
                    </button>
                  );
                }

                const isExternal = hs.action_url.startsWith("http");
                return (
                  <a
                    key={`badge-${hs.id}`}
                    href={hs.action_url}
                    target={isExternal ? "_blank" : undefined}
                    rel={isExternal ? "noopener noreferrer" : undefined}
                    style={badgeStyle}
                    title={`${hs.label}${hs.raw_value ? ` (${hs.raw_value})` : ""}`}
                    aria-label={`${hs.label}: ${hs.raw_value || hs.type}`}
                    onMouseEnter={() => {
                      setHoveredId(hs.id);
                      setActiveHint(hintText);
                    }}
                    onMouseLeave={() => {
                      setHoveredId(null);
                      setActiveHint(null);
                    }}
                    className={badgeClass}
                  >
                    {badgeContent}
                  </a>
                );
              })}
            </div>
          )}
        </div>

        {/* Barra de estado inferior de la tarjeta */}
        <div className="flex flex-wrap items-center justify-between gap-2 bg-slate-900/95 px-4 py-2 text-[11px] text-slate-300">
          <span className="truncate">{statusLine}</span>
          <span className="shrink-0 font-semibold text-indigo-300">Tarjeta Viva™</span>
        </div>
      </div>

      {/* Índice compacto interactivo de hotspots para acceso cómodo en pantallas pequeñas */}
      {placedHotspots.length > 0 && (
        <div
          aria-label="Accesos rápidos de zonas detectadas"
          className="flex flex-wrap gap-1.5"
        >
          {placedHotspots.map(({ hotspot: hs, index }) => {
            const palette = HOTSPOT_STYLE[hs.type] || HOTSPOT_STYLE.web;
            const isHovered = hoveredId === hs.id;
            const chipClass = `inline-flex min-h-[34px] items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-semibold transition ${
              isHovered
                ? "border-indigo-500 bg-indigo-50 text-indigo-900 shadow-sm"
                : "border-slate-200 bg-white text-slate-700 hover:border-indigo-300 hover:bg-slate-50"
            }`;

            const inner = (
              <>
                <span
                  className={`inline-flex h-4 w-4 items-center justify-center rounded-full text-[9px] font-bold ${palette.badge}`}
                >
                  {index}
                </span>
                <span className="max-w-[160px] truncate">{hs.label}</span>
              </>
            );

            if (hs.type === "product") {
              const linkedProduct = findLinkedProduct(hs);
              return (
                <button
                  key={`chip-${hs.id}`}
                  type="button"
                  onMouseEnter={() => setHoveredId(hs.id)}
                  onMouseLeave={() => setHoveredId(null)}
                  onClick={() => {
                    if (linkedProduct) onSelectProduct(linkedProduct);
                  }}
                  className={chipClass}
                >
                  {inner}
                </button>
              );
            }

            const isExternal = hs.action_url.startsWith("http");
            return (
              <a
                key={`chip-${hs.id}`}
                href={hs.action_url}
                target={isExternal ? "_blank" : undefined}
                rel={isExternal ? "noopener noreferrer" : undefined}
                onMouseEnter={() => setHoveredId(hs.id)}
                onMouseLeave={() => setHoveredId(null)}
                className={chipClass}
              >
                {inner}
              </a>
            );
          })}
        </div>
      )}
    </section>
  );
}
