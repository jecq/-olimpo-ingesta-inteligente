"use client";

import { useMemo, useState } from "react";
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Code2,
  Copy,
  Layers,
  Loader2,
  Send,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import { formatPen, getProvisionPreview } from "@/lib/api";
import type {
  CardIngestionResponse,
  ProvisionPreviewResponse,
} from "@/types/ingestion";

interface SellerPanelProps {
  card: CardIngestionResponse;
}

const ASSET_LABELS: Record<string, string> = {
  website: "Sitio Web",
  ecommerce: "Tienda Virtual",
  facebook: "Facebook",
  instagram: "Instagram",
  tiktok: "TikTok",
};

export function SellerPanel({ card }: SellerPanelProps) {
  const { classification, digital_gaps_audit: audit, merchant_profile: merchant } = card;

  const [quoteMode, setQuoteMode] = useState<"integral" | "modular">(
    audit.recommended_option === "modular" ? "modular" : "integral"
  );
  const [selectedModularKeys, setSelectedModularKeys] = useState<string[]>(() =>
    audit.modular_items.map((i) => i.asset_key)
  );
  const [copiedPitch, setCopiedPitch] = useState(false);
  const [provisionLoading, setProvisionLoading] = useState(false);
  const [provisionError, setProvisionError] = useState<string | null>(null);
  const [provisionData, setProvisionData] = useState<ProvisionPreviewResponse | null>(null);
  const [copiedJson, setCopiedJson] = useState(false);

  const selectedModularItems = useMemo(
    () => audit.modular_items.filter((item) => selectedModularKeys.includes(item.asset_key)),
    [audit.modular_items, selectedModularKeys]
  );

  const customModularTotals = useMemo(() => {
    const setup = selectedModularItems.reduce((acc, i) => acc + i.setup_pen, 0);
    const monthly = selectedModularItems.reduce((acc, i) => acc + i.monthly_maintenance_pen, 0);
    return {
      setup: Number(setup.toFixed(2)),
      monthly: Number(monthly.toFixed(2)),
    };
  }, [selectedModularItems]);

  const dynamicWhatsappText = useMemo(() => {
    const business = merchant.commercial_name || "su negocio";
    if (audit.missing_assets.length === 0) {
      return audit.whatsapp_pitch_text;
    }

    if (quoteMode === "integral") {
      return [
        `Hola *${business}* 👋`,
        `Desde *eOlimpo Enterprise* digitalizamos su tarjeta física en una *Tarjeta Viva* y los enrutamos a la vertical *${classification.target_saas}*.`,
        ``,
        `🔎 *Brechas digitales detectadas:* ${audit.missing_assets.map((k) => ASSET_LABELS[k] || k).join(", ")}.`,
        ``,
        `⭐ *${audit.integral_package.name}:*`,
        `• Implementación única: *${formatPen(audit.integral_package.setup_pen)}* (ahorra ${formatPen(audit.integral_package.setup_savings_pen)})`,
        `• Mantenimiento mensual: *${formatPen(audit.integral_package.monthly_maintenance_pen)}/mes*`,
        `• Incluye: Sitio Web, Mini-Tienda Virtual, Facebook, Instagram y TikTok.`,
        ``,
        `¿Coordinamos la activación hoy mismo?`,
      ].join("\n");
    }

    const lines = selectedModularItems.map(
      (i) =>
        `• ${i.short_label}: ${formatPen(i.setup_pen)} (mant. ${formatPen(i.monthly_maintenance_pen)}/mes)`
    );
    return [
      `Hola *${business}* 👋`,
      `Desde *eOlimpo Enterprise* preparamos una cotización modular para potenciar su presencia digital en *${classification.target_saas}*:`,
      ``,
      ...(lines.length ? lines : ["• Activación de Tarjeta Viva eOlimpo"]),
      ``,
      `💰 *Total Plan Modular:*`,
      `• Implementación única: *${formatPen(customModularTotals.setup)}*`,
      `• Mantenimiento mensual: *${formatPen(customModularTotals.monthly)}/mes*`,
      ``,
      `¿Activamos estos módulos para empezar a captar pedidos por WhatsApp y Yape/Plin?`,
    ].join("\n");
  }, [
    merchant.commercial_name,
    audit,
    classification.target_saas,
    quoteMode,
    selectedModularItems,
    customModularTotals,
  ]);

  const whatsappHref = useMemo(() => {
    const raw = merchant.whatsapp || merchant.phone || "";
    const digits = raw.replace(/\D+/g, "");
    const target = digits ? (digits.startsWith("51") ? digits : `51${digits}`) : "";
    const base = target ? `https://wa.me/${target}` : "https://wa.me/";
    return `${base}?text=${encodeURIComponent(dynamicWhatsappText)}`;
  }, [merchant.whatsapp, merchant.phone, dynamicWhatsappText]);

  const toggleModularAsset = (assetKey: string) => {
    setSelectedModularKeys((prev) =>
      prev.includes(assetKey) ? prev.filter((k) => k !== assetKey) : [...prev, assetKey]
    );
  };

  const handleCopyPitch = async () => {
    try {
      await navigator.clipboard.writeText(dynamicWhatsappText);
      setCopiedPitch(true);
      window.setTimeout(() => setCopiedPitch(false), 2000);
    } catch {
      // Clipboard no disponible
    }
  };

  const handleLoadProvisionPreview = async () => {
    setProvisionLoading(true);
    setProvisionError(null);
    try {
      const data = await getProvisionPreview({
        ingestion_id: card.ingestion_id,
        selected_quote_mode: quoteMode,
        selected_asset_keys: quoteMode === "modular" ? selectedModularKeys : undefined,
      });
      setProvisionData(data);
    } catch (err) {
      setProvisionError(err instanceof Error ? err.message : "No se pudo generar el contrato.");
    } finally {
      setProvisionLoading(false);
    }
  };

  const handleCopyJson = async () => {
    if (!provisionData) return;
    try {
      await navigator.clipboard.writeText(JSON.stringify(provisionData, null, 2));
      setCopiedJson(true);
      window.setTimeout(() => setCopiedJson(false), 2000);
    } catch {
      // noop
    }
  };

  const confidencePct = Math.round(classification.confidence_score * 100);

  return (
    <div className="space-y-5">
      {/* 1. Enrutamiento SaaS eOlimpo Enterprise */}
      <section className="rounded-2xl border border-indigo-200 bg-gradient-to-br from-indigo-950 via-indigo-900 to-violet-900 p-5 text-white shadow-md">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-wider text-indigo-200">
              Enrutamiento Automático · Taxonomía eOlimpo
            </p>
            <h2 className="mt-1 flex items-center gap-2 text-2xl font-extrabold tracking-tight">
              <Sparkles className="h-5 w-5 text-amber-300" aria-hidden="true" />
              {classification.target_saas}
            </h2>
          </div>
          <span className="rounded-full bg-white/15 px-3 py-1 text-xs font-bold text-emerald-300 backdrop-blur-sm">
            Confianza IA: {confidencePct}%
          </span>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-2.5 text-xs sm:grid-cols-3">
          <div className="rounded-xl bg-white/10 p-3">
            <span className="block text-indigo-200">Sector</span>
            <span className="mt-0.5 block font-semibold text-white">{classification.sector}</span>
          </div>
          <div className="rounded-xl bg-white/10 p-3">
            <span className="block text-indigo-200">Categoría</span>
            <span className="mt-0.5 block font-semibold text-white">{classification.category}</span>
          </div>
          <div className="rounded-xl bg-white/10 p-3">
            <span className="block text-indigo-200">Subcategoría</span>
            <span className="mt-0.5 block font-semibold text-white">
              {classification.subcategory}
            </span>
          </div>
        </div>

        {classification.reasoning && (
          <p className="mt-3 text-xs leading-relaxed text-indigo-100/90">
            {classification.reasoning}
          </p>
        )}
      </section>

      {/* 2. Auditoría de Brechas Digitales */}
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="flex items-center gap-2 text-base font-bold text-slate-900">
              <TrendingUp className="h-4 w-4 text-indigo-600" aria-hidden="true" />
              Auditoría de Brechas Digitales
            </h3>
            <p className="text-xs text-slate-500">
              Diagnóstico de canales detectados en la tarjeta física
            </p>
          </div>
          <div className="text-right">
            <span className="block text-xs font-medium text-slate-500">Madurez Digital</span>
            <span className="text-xl font-extrabold text-indigo-700">
              {audit.digital_maturity_score}/100
            </span>
          </div>
        </div>

        <div className="mt-3 h-2.5 w-full overflow-hidden rounded-full bg-slate-100">
          <div
            className="h-full rounded-full bg-gradient-to-r from-amber-500 via-indigo-500 to-emerald-500 transition-all"
            style={{ width: `${audit.digital_maturity_score}%` }}
          />
        </div>

        <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-5">
          {["website", "ecommerce", "facebook", "instagram", "tiktok"].map((key) => {
            const isPresent = audit.present_assets.includes(key);
            return (
              <div
                key={key}
                className={`flex items-center gap-2 rounded-xl border px-3 py-2.5 text-xs font-semibold ${
                  isPresent
                    ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                    : "border-rose-200 bg-rose-50 text-rose-800"
                }`}
              >
                {isPresent ? (
                  <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" aria-hidden="true" />
                ) : (
                  <AlertTriangle className="h-4 w-4 shrink-0 text-rose-500" aria-hidden="true" />
                )}
                <span className="truncate">{ASSET_LABELS[key] || key}</span>
              </div>
            );
          })}
        </div>
      </section>

      {/* 3. Cotizador Comercial Automático en PEN */}
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-base font-bold text-slate-900">
              Presupuesto Sugerido ({audit.currency})
            </h3>
            <p className="text-xs text-slate-500">{audit.tax_note}</p>
          </div>

          <div
            role="tablist"
            aria-label="Modalidad de cotización"
            className="inline-flex rounded-xl bg-slate-100 p-1"
          >
            <button
              type="button"
              role="tab"
              aria-selected={quoteMode === "integral"}
              onClick={() => setQuoteMode("integral")}
              className={`rounded-lg px-3 py-1.5 text-xs font-bold transition ${
                quoteMode === "integral"
                  ? "bg-white text-indigo-700 shadow-sm"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              Paquete Integral
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={quoteMode === "modular"}
              onClick={() => setQuoteMode("modular")}
              className={`rounded-lg px-3 py-1.5 text-xs font-bold transition ${
                quoteMode === "modular"
                  ? "bg-white text-indigo-700 shadow-sm"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              Servicios Parciales
            </button>
          </div>
        </div>

        {quoteMode === "integral" ? (
          <div className="rounded-2xl border-2 border-indigo-200 bg-indigo-50/50 p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <span className="inline-flex items-center rounded-full bg-indigo-600 px-2.5 py-0.5 text-[11px] font-bold text-white">
                  {audit.recommended_option === "integral"
                    ? "Opción Recomendada"
                    : audit.integral_package.code}
                </span>
                <h4 className="mt-1 text-base font-bold text-slate-900">
                  {audit.integral_package.name}
                </h4>
              </div>
              {audit.integral_package.setup_savings_pen > 0 && (
                <span className="rounded-lg bg-emerald-100 px-2.5 py-1 text-xs font-bold text-emerald-800">
                  Ahorras {formatPen(audit.integral_package.setup_savings_pen)}
                </span>
              )}
            </div>

            <p className="text-xs leading-relaxed text-slate-600">
              {audit.integral_package.description}
            </p>

            <div className="grid grid-cols-2 gap-3 pt-1">
              <div className="rounded-xl bg-white p-3 border border-indigo-100">
                <span className="block text-[11px] font-medium text-slate-500">
                  Implementación única
                </span>
                <span className="text-xl font-extrabold text-indigo-700">
                  {formatPen(audit.integral_package.setup_pen)}
                </span>
              </div>
              <div className="rounded-xl bg-white p-3 border border-indigo-100">
                <span className="block text-[11px] font-medium text-slate-500">
                  Mantenimiento mensual
                </span>
                <span className="text-xl font-extrabold text-slate-900">
                  {formatPen(audit.integral_package.monthly_maintenance_pen)}
                  <span className="text-xs font-medium text-slate-500">/mes</span>
                </span>
              </div>
            </div>
          </div>
        ) : (
          <div className="space-y-3">
            {audit.modular_items.length === 0 ? (
              <p className="rounded-xl bg-emerald-50 p-4 text-sm text-emerald-800">
                Este negocio ya cuenta con los 5 activos digitales base. Puedes ofrecerle upgrades
                del SaaS {classification.target_saas}.
              </p>
            ) : (
              <>
                <div className="space-y-2">
                  {audit.modular_items.map((item) => {
                    const checked = selectedModularKeys.includes(item.asset_key);
                    return (
                      <label
                        key={item.asset_key}
                        className={`flex cursor-pointer items-start gap-3 rounded-xl border p-3.5 transition ${
                          checked
                            ? "border-indigo-300 bg-indigo-50/40"
                            : "border-slate-200 bg-white hover:bg-slate-50"
                        }`}
                      >
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => toggleModularAsset(item.asset_key)}
                          className="mt-1 h-4 w-4 rounded accent-indigo-600"
                        />
                        <div className="min-w-0 flex-1">
                          <div className="flex flex-wrap items-center justify-between gap-1">
                            <span className="text-sm font-bold text-slate-900">{item.name}</span>
                            <span className="text-sm font-bold text-indigo-700">
                              {formatPen(item.setup_pen)}
                            </span>
                          </div>
                          <p className="mt-0.5 text-xs text-slate-600">{item.description}</p>
                          <p className="mt-1 text-[11px] font-medium text-slate-500">
                            Mantenimiento: {formatPen(item.monthly_maintenance_pen)}/mes · Código:{" "}
                            {item.code}
                          </p>
                        </div>
                      </label>
                    );
                  })}
                </div>

                <div className="grid grid-cols-2 gap-3 rounded-xl bg-slate-50 p-3.5 border border-slate-200">
                  <div>
                    <span className="block text-[11px] font-medium text-slate-500">
                      Subtotal implementación ({selectedModularItems.length} ítems)
                    </span>
                    <span className="text-lg font-extrabold text-indigo-700">
                      {formatPen(customModularTotals.setup)}
                    </span>
                  </div>
                  <div>
                    <span className="block text-[11px] font-medium text-slate-500">
                      Mantenimiento mensual
                    </span>
                    <span className="text-lg font-extrabold text-slate-900">
                      {formatPen(customModularTotals.monthly)}/mes
                    </span>
                  </div>
                </div>
              </>
            )}
          </div>
        )}

        {/* Acciones de cierre rápido por WhatsApp */}
        <div className="flex flex-col gap-2.5 pt-1 sm:flex-row">
          <a
            href={whatsappHref}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex min-h-[48px] flex-1 items-center justify-center gap-2 rounded-xl bg-emerald-600 px-4 py-3 text-sm font-bold text-white shadow-sm transition hover:bg-emerald-700"
          >
            <Send className="h-4 w-4" aria-hidden="true" />
            Compartir cotización por WhatsApp
          </a>
          <button
            type="button"
            onClick={handleCopyPitch}
            className="inline-flex min-h-[48px] items-center justify-center gap-2 rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm font-semibold text-slate-700 hover:bg-slate-50"
          >
            {copiedPitch ? (
              <>
                <Check className="h-4 w-4 text-emerald-600" aria-hidden="true" />
                Copiado
              </>
            ) : (
              <>
                <Copy className="h-4 w-4" aria-hidden="true" />
                Copiar pitch
              </>
            )}
          </button>
        </div>
      </section>

      {/* 4. Contrato Webhook Simulado hacia SaaS Opti[NN] */}
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="flex items-center gap-2 text-sm font-bold text-slate-900">
              <Layers className="h-4 w-4 text-indigo-600" aria-hidden="true" />
              Contrato de Provisión Desacoplada ({classification.target_saas})
            </h3>
            <p className="text-xs text-slate-500">
              Simula el payload webhook (`POST /api/v1/provision/preview`) sin acoplar sistemas
              externos.
            </p>
          </div>
          <button
            type="button"
            onClick={handleLoadProvisionPreview}
            disabled={provisionLoading}
            className="inline-flex min-h-[42px] items-center gap-1.5 rounded-xl bg-slate-900 px-4 py-2 text-xs font-bold text-white transition hover:bg-slate-800 disabled:opacity-60"
          >
            {provisionLoading ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
            ) : (
              <Code2 className="h-3.5 w-3.5" aria-hidden="true" />
            )}
            {provisionData ? "Actualizar contrato JSON" : "Previsualizar contrato JSON"}
          </button>
        </div>

        {provisionError && (
          <p role="alert" className="rounded-xl bg-rose-50 p-3 text-xs text-rose-700">
            {provisionError}
          </p>
        )}

        {provisionData && (
          <div className="space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-slate-100 px-3 py-2 text-[11px] font-mono text-slate-700">
              <span className="truncate">POST {provisionData.webhook_target_pattern}</span>
              <button
                type="button"
                onClick={handleCopyJson}
                className="inline-flex items-center gap-1 rounded-md bg-white px-2 py-1 font-sans text-[11px] font-semibold text-slate-700 shadow-sm hover:bg-slate-50"
              >
                {copiedJson ? (
                  <>
                    <Check className="h-3 w-3 text-emerald-600" aria-hidden="true" />
                    Copiado
                  </>
                ) : (
                  <>
                    <Copy className="h-3 w-3" aria-hidden="true" />
                    Copiar JSON
                  </>
                )}
              </button>
            </div>
            <pre className="max-h-80 overflow-auto rounded-xl bg-slate-950 p-4 text-[11px] leading-relaxed text-emerald-300">
              {JSON.stringify(provisionData, null, 2)}
            </pre>
          </div>
        )}
      </section>
    </div>
  );
}
