"use client";

import { useCallback, useEffect, useId, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  CheckCircle2,
  CreditCard,
  ExternalLink,
  Loader2,
  Package,
  Save,
  ShieldAlert,
  TrendingUp,
} from "lucide-react";
import { VoucherVerifyDialog } from "@/components/VoucherVerifyDialog";
import {
  ApiHttpError,
  formatPen,
  getCmsDiagnostic,
  getPublicSmartCard,
  listCmsCards,
  listCmsPayments,
  patchCmsCard,
  presignVoucherUpload,
  submitYapePlinVoucher,
  uploadBinaryToR2WithProgress,
} from "@/lib/api";
import { loadGoogleSession, type GoogleSession } from "@/lib/auth";
import type {
  CmsCardSummary,
  CmsPaymentItem,
  DiagnosticAudit,
  SmartCardItem,
  VisibilityMode,
} from "@/types/v2";

type CmsTab = "catalog" | "diagnostic" | "payments";

export default function CmsDashboardPage() {
  const router = useRouter();
  const [session, setSession] = useState<GoogleSession | null>(null);
  const [authChecked, setAuthChecked] = useState(false);

  const [cards, setCards] = useState<CmsCardSummary[]>([]);
  const [selectedSlug, setSelectedSlug] = useState<string>("");
  const [activeTab, setActiveTab] = useState<CmsTab>("catalog");

  // Estado editable del catálogo y tarjeta
  const [businessName, setBusinessName] = useState("");
  const [visibility, setVisibility] = useState<VisibilityMode>("PUBLIC_PUBLISHED");
  const [items, setItems] = useState<SmartCardItem[]>([]);
  const [savingCard, setSavingCard] = useState(false);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);

  // Diagnóstico digital y pagos
  const [diagnostic, setDiagnostic] = useState<DiagnosticAudit | null>(null);
  const [payments, setPayments] = useState<CmsPaymentItem[]>([]);
  const [selectedPayment, setSelectedPayment] = useState<CmsPaymentItem | null>(null);

  // Subida de nuevo comprobante Yape/Plin
  const [voucherMethod, setVoucherMethod] = useState<"YAPE" | "PLIN">("YAPE");
  const [voucherAmount, setVoucherAmount] = useState("79.00");
  const [voucherOpCode, setVoucherOpCode] = useState("");
  const [voucherReceiver, setVoucherReceiver] = useState("+51999111222");
  const [voucherFile, setVoucherFile] = useState<File | null>(null);
  const [fraudAlert, setFraudAlert] = useState<string | null>(null);
  const [voucherSuccess, setVoucherSuccess] = useState<string | null>(null);
  const [submittingVoucher, setSubmittingVoucher] = useState(false);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const slugSelectId = useId();
  const bizNameId = useId();
  const visibilityId = useId();
  const opCodeId = useId();
  const amountId = useId();
  const receiverId = useId();
  const voucherFileId = useId();

  useEffect(() => {
    const active = loadGoogleSession();
    if (!active) {
      router.replace("/login");
      return;
    }
    setSession(active);
    setAuthChecked(true);
  }, [router]);

  const loadWorkspace = useCallback(async (idToken: string, targetSlug?: string) => {
    setLoading(true);
    setError(null);
    try {
      const cardList = await listCmsCards(idToken);
      setCards(cardList);

      const chosen =
        cardList.find((c) => c.slug === targetSlug) || cardList[0] || null;
      if (chosen) {
        setSelectedSlug(chosen.slug);
        setBusinessName(chosen.business_name);
        setVisibility(chosen.visibility);

        const [diagResp, payResp] = await Promise.all([
          getCmsDiagnostic(idToken, chosen.slug).catch(() => null),
          listCmsPayments(idToken, chosen.merchant_id),
        ]);
        setDiagnostic(diagResp);
        setPayments(payResp);

        if (chosen.visibility === "PUBLIC_PUBLISHED") {
          const fullCard = await getPublicSmartCard(chosen.slug).catch(() => null);
          if (fullCard) setItems(fullCard.items);
        }
      } else {
        setPayments(await listCmsPayments(idToken));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo cargar el CMS del dueño.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (session) {
      void loadWorkspace(session.idToken);
    }
  }, [session, loadWorkspace]);

  const activeCard = cards.find((c) => c.slug === selectedSlug) || null;

  const handleSaveCatalog = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!session || !selectedSlug) return;
    setSavingCard(true);
    setSaveMessage(null);
    setError(null);
    try {
      const updated = await patchCmsCard(session.idToken, selectedSlug, {
        business_name: businessName.trim(),
        visibility,
        items: items.map((i) => ({
          sku: i.sku,
          title: i.title,
          kind: i.kind,
          price_pen: i.price_pen,
          available: i.available !== false,
        })),
      });
      setItems(updated.items);
      setSaveMessage("Cambios publicados y revalidados contra SmartCardAssetContract v2.0.");
      await loadWorkspace(session.idToken, selectedSlug);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error guardando cambios del CMS.");
    } finally {
      setSavingCard(false);
    }
  };

  const handleSubmitVoucher = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!session || !activeCard || !voucherFile) {
      setFraudAlert("Selecciona la imagen del comprobante Yape/Plin primero.");
      return;
    }
    setSubmittingVoucher(true);
    setFraudAlert(null);
    setVoucherSuccess(null);

    try {
      const presign = await presignVoucherUpload(session.idToken, {
        merchant_id: activeCard.merchant_id,
        mime_type: voucherFile.type || "image/jpeg",
        size_bytes: voucherFile.size,
      });
      await uploadBinaryToR2WithProgress(presign.upload_url, voucherFile, () => {});

      const nowMinuteUtc = new Date().toISOString().slice(0, 16);
      await submitYapePlinVoucher(session.idToken, `vp-${crypto.randomUUID()}`, {
        merchant_id: activeCard.merchant_id,
        method: voucherMethod,
        amount_pen: Number(voucherAmount),
        operation_code: voucherOpCode.trim(),
        operation_minute_utc: nowMinuteUtc,
        receiver_identifier: voucherReceiver.trim(),
        voucher_object_key: presign.object_key,
      });

      setVoucherOpCode("");
      setVoucherFile(null);
      setVoucherSuccess("Comprobante registrado en PENDING_MANUAL_REVIEW dentro de vouchers/*.");
      setPayments(await listCmsPayments(session.idToken, activeCard.merchant_id));
    } catch (err) {
      if (err instanceof ApiHttpError && (err.status === 409 || err.code === "DUPLICATE_VOUCHER_BLOCKED")) {
        setFraudAlert(`DUPLICATE_VOUCHER_BLOCKED: ${err.message}`);
      } else {
        setFraudAlert(err instanceof Error ? err.message : "Error registrando comprobante.");
      }
    } finally {
      setSubmittingVoucher(false);
    }
  };

  if (!authChecked || loading) {
    return (
      <div className="mx-auto flex max-w-xl items-center justify-center gap-2 py-24 text-sm text-slate-500">
        <Loader2 className="h-5 w-5 animate-spin text-indigo-600" aria-hidden="true" />
        Cargando Panel Administrativo del Dueño...
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-5xl px-4 py-6 space-y-6">
      <header className="flex flex-col gap-4 rounded-3xl border border-slate-200 bg-white p-5 shadow-sm sm:flex-row sm:items-center sm:justify-between">
        <div>
          <span className="text-[11px] font-bold uppercase tracking-wide text-indigo-600">
            Merchant CMS · Propiedad Verificada
          </span>
          <h1 className="text-2xl font-extrabold text-slate-900">Panel del Dueño</h1>
        </div>

        {cards.length > 0 && (
          <div className="flex items-center gap-2">
            <label htmlFor={slugSelectId} className="text-xs font-bold text-slate-600">
              Tarjeta:
            </label>
            <select
              id={slugSelectId}
              value={selectedSlug}
              onChange={(e) => session && void loadWorkspace(session.idToken, e.target.value)}
              className="min-h-[42px] rounded-xl border border-slate-300 bg-white px-3 text-xs font-semibold text-slate-800"
            >
              {cards.map((c) => (
                <option key={c.slug} value={c.slug}>
                  {c.business_name} ({c.target_vertical})
                </option>
              ))}
            </select>
            {activeCard && (
              <Link
                href={`/c/${activeCard.slug}`}
                className="inline-flex min-h-[42px] items-center gap-1 rounded-xl border border-indigo-200 bg-indigo-50 px-3 text-xs font-bold text-indigo-700 hover:bg-indigo-100"
              >
                Ver Pública
                <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            )}
          </div>
        )}
      </header>

      {error && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-2xl border border-rose-200 bg-rose-50 p-4 text-xs text-rose-900"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        {(
          [
            { id: "catalog", label: "Mi Catálogo y Tarjeta", icon: Package },
            { id: "diagnostic", label: "Diagnóstico Olimpo", icon: TrendingUp },
            { id: "payments", label: "Cobranzas y Antifraude", icon: CreditCard },
          ] as const
        ).map((tab) => {
          const Icon = tab.icon;
          const active = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              className={`inline-flex min-h-[44px] items-center gap-2 rounded-2xl px-4 py-2 text-xs font-bold transition ${
                active
                  ? "bg-indigo-600 text-white shadow"
                  : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
              }`}
            >
              <Icon className="h-4 w-4" aria-hidden="true" />
              {tab.label}
            </button>
          );
        })}
      </div>

      {activeTab === "catalog" && (
        <form
          onSubmit={handleSaveCatalog}
          className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm space-y-5"
        >
          {!activeCard ? (
            <p className="text-sm text-slate-600">
              No hay tarjetas asociadas aún. Sube una desde{" "}
              <Link href="/upload" className="font-bold text-indigo-600 underline">
                Ingesta Multi-Formato
              </Link>
              .
            </p>
          ) : (
            <>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div className="space-y-1">
                  <label htmlFor={bizNameId} className="block text-xs font-bold text-slate-700">
                    Nombre Comercial
                  </label>
                  <input
                    id={bizNameId}
                    name="business_name"
                    type="text"
                    required
                    value={businessName}
                    onChange={(e) => setBusinessName(e.target.value)}
                    className="min-h-[46px] w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div className="space-y-1">
                  <label htmlFor={visibilityId} className="block text-xs font-bold text-slate-700">
                    Visibilidad de Tarjeta Pública
                  </label>
                  <select
                    id={visibilityId}
                    name="visibility"
                    value={visibility}
                    onChange={(e) => setVisibility(e.target.value as VisibilityMode)}
                    className="min-h-[46px] w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
                  >
                    <option value="PUBLIC_PUBLISHED">PUBLIC_PUBLISHED (Pública)</option>
                    <option value="UNLISTED">UNLISTED (Oculta)</option>
                    <option value="PRIVATE_DRAFT">PRIVATE_DRAFT (Borrador privado)</option>
                  </select>
                </div>
              </div>

              <div className="space-y-3">
                <h2 className="text-sm font-extrabold text-slate-900">
                  Productos y Servicios ({items.length})
                </h2>
                {items.map((item, idx) => (
                  <div
                    key={item.sku}
                    className="grid grid-cols-1 gap-3 rounded-2xl border border-slate-200 bg-slate-50 p-3 sm:grid-cols-12 sm:items-center"
                  >
                    <div className="sm:col-span-5">
                      <label className="mb-1 block text-[11px] font-bold text-slate-600">
                        Título ({item.sku})
                      </label>
                      <input
                        type="text"
                        value={item.title}
                        onChange={(e) => {
                          const next = [...items];
                          next[idx] = { ...item, title: e.target.value };
                          setItems(next);
                        }}
                        className="min-h-[40px] w-full rounded-xl border border-slate-300 bg-white px-3 text-xs"
                      />
                    </div>
                    <div className="sm:col-span-3">
                      <label className="mb-1 block text-[11px] font-bold text-slate-600">
                        Precio PEN
                      </label>
                      <input
                        type="text"
                        inputMode="decimal"
                        value={item.price_pen ?? ""}
                        onChange={(e) => {
                          const next = [...items];
                          const val = e.target.value.trim();
                          next[idx] = {
                            ...item,
                            price_pen: val === "" ? null : Number(val),
                          };
                          setItems(next);
                        }}
                        className="min-h-[40px] w-full rounded-xl border border-slate-300 bg-white px-3 text-xs"
                      />
                    </div>
                    <div className="sm:col-span-4 flex items-center gap-2 pt-4 sm:pt-5">
                      <input
                        id={`avail-${item.sku}`}
                        type="checkbox"
                        checked={item.available !== false}
                        onChange={(e) => {
                          const next = [...items];
                          next[idx] = { ...item, available: e.target.checked };
                          setItems(next);
                        }}
                        className="h-4 w-4 accent-indigo-600"
                      />
                      <label htmlFor={`avail-${item.sku}`} className="text-xs font-semibold">
                        Disponible en tienda
                      </label>
                    </div>
                  </div>
                ))}
              </div>

              {saveMessage && (
                <div className="flex items-center gap-2 rounded-2xl border border-emerald-200 bg-emerald-50 p-3 text-xs font-semibold text-emerald-900">
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" aria-hidden="true" />
                  <span>{saveMessage}</span>
                </div>
              )}

              <button
                type="submit"
                disabled={savingCard}
                className="inline-flex min-h-[48px] items-center gap-2 rounded-2xl bg-indigo-600 px-5 py-3 text-sm font-bold text-white shadow hover:bg-indigo-700 disabled:opacity-60"
              >
                <Save className="h-4 w-4" aria-hidden="true" />
                {savingCard ? "Guardando..." : "Guardar cambios en Tarjeta"}
              </button>
            </>
          )}
        </form>
      )}

      {activeTab === "diagnostic" && (
        <section className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm space-y-5">
          {!diagnostic ? (
            <p className="text-sm text-slate-600">No hay auditoría digital registrada.</p>
          ) : (
            <>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                <div className="rounded-2xl bg-indigo-950 p-4 text-white">
                  <p className="text-xs font-semibold text-indigo-200">Automation Score</p>
                  <p className="text-3xl font-extrabold">{diagnostic.automation_score}/100</p>
                  <p className="text-xs text-amber-300">{diagnostic.maturity_level}</p>
                </div>
                <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4">
                  <p className="text-xs font-semibold text-slate-500">Plan Parcial (Prioridad HIGH)</p>
                  <p className="text-2xl font-extrabold text-slate-900">
                    {formatPen(diagnostic.partial_pen)}
                  </p>
                </div>
                <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-4">
                  <p className="text-xs font-semibold text-emerald-800">Paquete Integral (-15%)</p>
                  <p className="text-2xl font-extrabold text-emerald-900">
                    {formatPen(diagnostic.integral_pen)}
                  </p>
                </div>
              </div>

              <div className="space-y-2">
                <h2 className="text-sm font-extrabold text-slate-900">
                  Brechas Detectadas ({diagnostic.missing_channels.length})
                </h2>
                <div className="flex flex-wrap gap-2">
                  {diagnostic.missing_channels.map((ch) => (
                    <span
                      key={ch}
                      className="rounded-full border border-rose-200 bg-rose-50 px-3 py-1 text-xs font-bold text-rose-800"
                    >
                      {ch}
                    </span>
                  ))}
                </div>
              </div>

              <div className="space-y-2">
                <h2 className="text-sm font-extrabold text-slate-900">Servicios Recomendados</h2>
                <div className="space-y-2">
                  {diagnostic.recommended_services.map((srv) => (
                    <div
                      key={srv.service_code}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-slate-200 p-3 text-xs"
                    >
                      <div>
                        <span className="mr-2 rounded bg-slate-900 px-2 py-0.5 text-[10px] font-bold text-white">
                          {srv.priority}
                        </span>
                        <strong className="text-slate-900">{srv.name}</strong>
                        <p className="mt-0.5 text-slate-500">{srv.reason}</p>
                      </div>
                      <span className="text-sm font-extrabold text-indigo-700">
                        {formatPen(srv.reference_price_pen)}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            </>
          )}
        </section>
      )}

      {activeTab === "payments" && (
        <div className="space-y-6">
          <section className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm space-y-4">
            <h2 className="text-base font-extrabold text-slate-900">
              Bandeja de Pagos Culqi y Vouchers Yape/Plin
            </h2>

            {payments.length === 0 ? (
              <p className="text-xs text-slate-500">Sin pagos registrados todavía para este comercio.</p>
            ) : (
              <div className="space-y-3">
                {payments.map((p) => (
                  <div
                    key={p.payment_id}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 p-4 text-xs"
                  >
                    <div className="space-y-1">
                      <div className="flex items-center gap-2">
                        <span className="rounded-full bg-slate-900 px-2.5 py-0.5 text-[11px] font-bold text-white">
                          {p.method}
                        </span>
                        <strong className="text-sm text-slate-900">
                          {formatPen(p.amount_pen)}
                        </strong>
                        <span
                          className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold ${
                            p.status.startsWith("VERIFIED")
                              ? "bg-emerald-100 text-emerald-800"
                              : p.status === "DUPLICATE_VOUCHER_BLOCKED"
                                ? "bg-rose-100 text-rose-800"
                                : "bg-amber-100 text-amber-800"
                          }`}
                        >
                          {p.status}
                        </span>
                      </div>
                      <p className="font-mono text-[11px] text-slate-500">
                        ID: {p.payment_id}
                      </p>
                    </div>

                    {p.voucher_presigned_url && (
                      <button
                        type="button"
                        onClick={() => setSelectedPayment(p)}
                        className="inline-flex min-h-[40px] items-center gap-1.5 rounded-xl bg-indigo-600 px-3.5 py-2 text-xs font-bold text-white hover:bg-indigo-700"
                      >
                        Revisar Comprobante
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>

          {activeCard && (
            <form
              onSubmit={handleSubmitVoucher}
              className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm space-y-4"
            >
              <h2 className="text-base font-extrabold text-slate-900">
                Registrar Comprobante Yape / Plin en R2 Privado (<code>vouchers/*</code>)
              </h2>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <span className="mb-1 block text-xs font-bold text-slate-700">Billetera</span>
                  <div className="flex gap-3 pt-1 text-xs font-semibold">
                    {(["YAPE", "PLIN"] as const).map((m) => (
                      <label key={m} className="inline-flex items-center gap-1.5 cursor-pointer">
                        <input
                          type="radio"
                          name="voucher_method"
                          checked={voucherMethod === m}
                          onChange={() => setVoucherMethod(m)}
                          className="accent-indigo-600"
                        />
                        {m}
                      </label>
                    ))}
                  </div>
                </div>

                <div>
                  <label htmlFor={amountId} className="mb-1 block text-xs font-bold text-slate-700">
                    Monto exacto PEN
                  </label>
                  <input
                    id={amountId}
                    type="text"
                    inputMode="decimal"
                    required
                    value={voucherAmount}
                    onChange={(e) => setVoucherAmount(e.target.value)}
                    className="min-h-[44px] w-full rounded-xl border border-slate-300 px-3 text-sm"
                  />
                </div>

                <div>
                  <label htmlFor={opCodeId} className="mb-1 block text-xs font-bold text-slate-700">
                    Código de Operación
                  </label>
                  <input
                    id={opCodeId}
                    type="text"
                    required
                    autoCorrect="off"
                    autoCapitalize="none"
                    spellCheck={false}
                    value={voucherOpCode}
                    onChange={(e) => setVoucherOpCode(e.target.value)}
                    placeholder="OP-123456"
                    className="min-h-[44px] w-full rounded-xl border border-slate-300 px-3 text-sm"
                  />
                </div>

                <div>
                  <label htmlFor={receiverId} className="mb-1 block text-xs font-bold text-slate-700">
                    Teléfono Receptor
                  </label>
                  <input
                    id={receiverId}
                    type="text"
                    required
                    value={voucherReceiver}
                    onChange={(e) => setVoucherReceiver(e.target.value)}
                    className="min-h-[44px] w-full rounded-xl border border-slate-300 px-3 text-sm"
                  />
                </div>
              </div>

              <div>
                <label htmlFor={voucherFileId} className="mb-1 block text-xs font-bold text-slate-700">
                  Captura del Voucher (JPG/PNG/WebP)
                </label>
                <input
                  id={voucherFileId}
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                  onChange={(e) => setVoucherFile(e.target.files?.[0] || null)}
                  className="block w-full rounded-xl border border-dashed border-slate-300 bg-slate-50 p-3 text-xs"
                />
              </div>

              {fraudAlert && (
                <div
                  role="alert"
                  className="flex items-start gap-2 rounded-2xl border border-rose-300 bg-rose-50 p-3 text-xs font-bold text-rose-900"
                >
                  <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" aria-hidden="true" />
                  <span>{fraudAlert}</span>
                </div>
              )}

              {voucherSuccess && (
                <div className="flex items-center gap-2 rounded-2xl border border-emerald-200 bg-emerald-50 p-3 text-xs font-bold text-emerald-900">
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" aria-hidden="true" />
                  <span>{voucherSuccess}</span>
                </div>
              )}

              <button
                type="submit"
                disabled={submittingVoucher}
                className="inline-flex min-h-[46px] items-center gap-2 rounded-2xl bg-slate-900 px-5 py-2.5 text-xs font-bold text-white hover:bg-slate-800 disabled:opacity-60"
              >
                {submittingVoucher ? "Subiendo a R2..." : "Enviar Comprobante a Revisión"}
              </button>
            </form>
          )}
        </div>
      )}

      {session && (
        <VoucherVerifyDialog
          payment={selectedPayment}
          idToken={session.idToken}
          onClose={() => setSelectedPayment(null)}
          onApproved={(updated) => {
            setPayments((prev) =>
              prev.map((p) => (p.payment_id === updated.payment_id ? updated : p))
            );
          }}
        />
      )}
    </div>
  );
}
