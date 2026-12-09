"use client";

import { useEffect, useId, useMemo, useRef, useState } from "react";
import {
  CheckCircle2,
  CreditCard,
  Minus,
  Plus,
  QrCode,
  Send,
  ShoppingBag,
  Smartphone,
  X,
} from "lucide-react";
import { formatPen, resolveMediaUrl } from "@/lib/api";
import type { MerchantProfile, ProductDetected } from "@/types/ingestion";

type PaymentMethod = "yape" | "plin" | "card";

interface QuickBuyModalProps {
  product: ProductDetected | null;
  merchant: MerchantProfile;
  onClose: () => void;
}

export function QuickBuyModal({ product, merchant, onClose }: QuickBuyModalProps) {
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const titleId = useId();
  const [quantity, setQuantity] = useState(1);
  const [paymentMethod, setPaymentMethod] = useState<PaymentMethod>("yape");
  const [customerName, setCustomerName] = useState("");
  const [customerPhone, setCustomerPhone] = useState("");
  const [cardLast4, setCardLast4] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [orderCode, setOrderCode] = useState<string | null>(null);

  // Abrir / cerrar mediante showModal() nativo
  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;

    if (product) {
      setQuantity(1);
      setPaymentMethod("yape");
      setSubmitting(false);
      setOrderCode(null);
      if (!dialog.open) {
        dialog.showModal();
      }
    } else if (dialog.open) {
      dialog.close();
    }
  }, [product]);

  // Fallback de light-dismiss para navegadores sin closedby (Safari)
  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if ("closedBy" in HTMLDialogElement.prototype) return;

    let pressedOutside = false;
    const isOutside = (e: PointerEvent) => {
      const rect = dialog.getBoundingClientRect();
      return (
        e.clientX < rect.left ||
        e.clientX > rect.right ||
        e.clientY < rect.top ||
        e.clientY > rect.bottom
      );
    };

    const onPointerDown = (e: PointerEvent) => {
      pressedOutside = isOutside(e);
    };
    const onPointerUp = (e: PointerEvent) => {
      if (pressedOutside && isOutside(e) && dialog.open) {
        dialog.close();
      }
      pressedOutside = false;
    };

    dialog.addEventListener("pointerdown", onPointerDown);
    dialog.addEventListener("pointerup", onPointerUp);
    return () => {
      dialog.removeEventListener("pointerdown", onPointerDown);
      dialog.removeEventListener("pointerup", onPointerUp);
    };
  }, []);

  const totalPen = useMemo(() => {
    if (!product) return 0;
    return Number((product.price_pen * quantity).toFixed(2));
  }, [product, quantity]);

  const merchantPhoneDigits = useMemo(() => {
    const raw = merchant.whatsapp || merchant.phone || "";
    const digits = raw.replace(/\D+/g, "");
    if (!digits) return "";
    return digits.startsWith("51") ? digits : `51${digits}`;
  }, [merchant.phone, merchant.whatsapp]);

  const whatsappReceiptHref = useMemo(() => {
    if (!product || !orderCode) return "#";
    const methodLabel =
      paymentMethod === "yape"
        ? "Yape"
        : paymentMethod === "plin"
          ? "Plin"
          : "Tarjeta";
    const text = [
      `Hola *${merchant.commercial_name}* 👋`,
      `Acabo de realizar un pedido desde su *Tarjeta Viva*:`,
      `• Orden: *${orderCode}*`,
      `• Producto: ${product.name} (${product.sku_code})`,
      `• Cantidad: ${quantity}`,
      `• Total: *${formatPen(totalPen)}*`,
      `• Pago simulado: ${methodLabel}`,
      customerName ? `• Cliente: ${customerName}` : null,
    ]
      .filter(Boolean)
      .join("\n");

    const base = merchantPhoneDigits
      ? `https://wa.me/${merchantPhoneDigits}`
      : "https://wa.me/";
    return `${base}?text=${encodeURIComponent(text)}`;
  }, [product, orderCode, paymentMethod, merchant.commercial_name, quantity, totalPen, customerName, merchantPhoneDigits]);

  const handleCloseEvent = () => {
    const dialog = dialogRef.current;
    if (dialog) {
      dialog.returnValue = "";
    }
    onClose();
  };

  const handleConfirmOrder = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!product || submitting) return;
    setSubmitting(true);
    window.setTimeout(() => {
      const code = `ORD-${Math.random().toString(36).slice(2, 6).toUpperCase()}-${Date.now()
        .toString()
        .slice(-3)}`;
      setOrderCode(code);
      setSubmitting(false);
    }, 550);
  };

  return (
    <dialog
      ref={dialogRef}
      {...({ closedby: "any" } as Record<string, string>)}
      aria-labelledby={titleId}
      onClose={handleCloseEvent}
      className="m-auto w-[min(94vw,460px)] max-h-[90dvh] flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white p-0 text-slate-900 shadow-2xl"
    >
      {product && (
        <>
          <div className="flex items-start justify-between gap-3 border-b border-slate-100 px-5 py-4">
            <div className="min-w-0">
              <span className="inline-flex items-center gap-1 rounded-full bg-indigo-50 px-2.5 py-0.5 text-[11px] font-semibold text-indigo-700">
                <ShoppingBag className="h-3 w-3" aria-hidden="true" />
                Compra Rápida · {product.sku_code}
              </span>
              <h1 id={titleId} className="mt-1 text-lg font-bold leading-snug text-slate-900">
                {product.name}
              </h1>
            </div>
            <button
              type="button"
              onClick={() => dialogRef.current?.close()}
              aria-label="Cerrar modal de compra rápida"
              className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl text-slate-500 transition hover:bg-slate-100 hover:text-slate-900 focus-visible:outline-2 focus-visible:outline-indigo-600"
            >
              <X className="h-5 w-5" aria-hidden="true" />
            </button>
          </div>

          <div className="overflow-y-auto px-5 py-4">
            {orderCode ? (
              <div className="space-y-4 py-2 text-center" role="status" aria-live="polite">
                <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-emerald-100 text-emerald-600">
                  <CheckCircle2 className="h-8 w-8" aria-hidden="true" />
                </div>
                <div>
                  <p className="text-xs font-semibold uppercase tracking-wider text-emerald-700">
                    Pago Simulado Confirmado
                  </p>
                  <h2 className="mt-1 text-xl font-bold text-slate-900">{orderCode}</h2>
                  <p className="mt-1 text-sm text-slate-600">
                    Tu pedido en <strong>{merchant.commercial_name}</strong> está listo para
                    coordinar entrega.
                  </p>
                </div>

                <div className="rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-left text-sm">
                  <div className="flex justify-between py-1">
                    <span className="text-slate-500">Producto</span>
                    <span className="font-medium text-slate-900">{product.name}</span>
                  </div>
                  <div className="flex justify-between py-1">
                    <span className="text-slate-500">Cantidad</span>
                    <span className="font-medium text-slate-900">{quantity} unid.</span>
                  </div>
                  <div className="flex justify-between py-1">
                    <span className="text-slate-500">Medio de pago</span>
                    <span className="font-medium uppercase text-slate-900">{paymentMethod}</span>
                  </div>
                  <div className="mt-2 flex justify-between border-t border-slate-200 pt-2 text-base font-bold">
                    <span>Total pagado</span>
                    <span className="text-indigo-700">{formatPen(totalPen)}</span>
                  </div>
                </div>

                <div className="flex flex-col gap-2.5 pt-1">
                  <a
                    href={whatsappReceiptHref}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex min-h-[48px] w-full items-center justify-center gap-2 rounded-xl bg-emerald-600 px-4 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-emerald-700"
                  >
                    <Send className="h-4 w-4" aria-hidden="true" />
                    Enviar constancia por WhatsApp
                  </a>
                  <button
                    type="button"
                    onClick={() => dialogRef.current?.close()}
                    className="inline-flex min-h-[48px] w-full items-center justify-center rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50"
                  >
                    Volver a la Tarjeta Viva
                  </button>
                </div>
              </div>
            ) : (
              <form onSubmit={handleConfirmOrder} className="space-y-4">
                {/* Resumen del producto recortado */}
                <div className="flex items-center gap-3.5 rounded-xl border border-slate-200 bg-slate-50 p-3">
                  {product.crop_url ? (
                    <div className="flex h-16 w-16 shrink-0 items-center justify-center overflow-hidden rounded-lg border border-slate-200 bg-white p-1">
                      <img
                        src={resolveMediaUrl(product.crop_url)}
                        alt={product.name}
                        className="max-h-full max-w-full h-auto w-auto object-contain"
                      />
                    </div>
                  ) : (
                    <div className="flex h-16 w-16 shrink-0 items-center justify-center rounded-lg bg-indigo-100 text-indigo-600">
                      <ShoppingBag className="h-6 w-6" aria-hidden="true" />
                    </div>
                  )}
                  <div className="min-w-0 flex-1">
                    {product.description && (
                      <p className="line-clamp-2 text-xs text-slate-600">{product.description}</p>
                    )}
                    <div className="mt-1 flex items-baseline gap-2">
                      <span className="text-base font-bold text-indigo-700">
                        {formatPen(product.price_pen)}
                      </span>
                      {product.price_estimated && (
                        <span className="text-[11px] text-amber-700">(precio ref.)</span>
                      )}
                    </div>
                  </div>
                </div>

                {/* Selector de cantidad */}
                <div className="flex items-center justify-between rounded-xl border border-slate-200 px-3.5 py-2.5">
                  <span className="text-sm font-medium text-slate-700">Cantidad</span>
                  <div className="flex items-center gap-3">
                    <button
                      type="button"
                      onClick={() => setQuantity((q) => Math.max(1, q - 1))}
                      aria-label="Disminuir cantidad"
                      className="inline-flex h-11 w-11 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-700 hover:bg-slate-100"
                    >
                      <Minus className="h-4 w-4" aria-hidden="true" />
                    </button>
                    <span className="min-w-[2rem] text-center text-base font-bold tabular-nums">
                      {quantity}
                    </span>
                    <button
                      type="button"
                      onClick={() => setQuantity((q) => Math.min(99, q + 1))}
                      aria-label="Aumentar cantidad"
                      className="inline-flex h-11 w-11 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-700 hover:bg-slate-100"
                    >
                      <Plus className="h-4 w-4" aria-hidden="true" />
                    </button>
                  </div>
                </div>

                {/* Datos básicos del comprador */}
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label
                      htmlFor="buyer-name"
                      className="mb-1 block text-xs font-semibold text-slate-700"
                    >
                      Tu nombre <span aria-hidden="true">*</span>
                    </label>
                    <input
                      id="buyer-name"
                      name="buyer_name"
                      type="text"
                      required
                      autoComplete="name"
                      value={customerName}
                      onChange={(e) => setCustomerName(e.target.value)}
                      placeholder="Ej. Carlos Mendoza"
                      className="min-h-[48px] w-full rounded-xl border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-indigo-600 focus:outline-none focus:ring-2 focus:ring-indigo-100"
                    />
                  </div>
                  <div>
                    <label
                      htmlFor="buyer-phone"
                      className="mb-1 block text-xs font-semibold text-slate-700"
                    >
                      Tu WhatsApp <span aria-hidden="true">*</span>
                    </label>
                    <input
                      id="buyer-phone"
                      name="buyer_phone"
                      type="tel"
                      inputMode="tel"
                      required
                      autoComplete="tel"
                      value={customerPhone}
                      onChange={(e) => setCustomerPhone(e.target.value)}
                      placeholder="999 888 777"
                      className="min-h-[48px] w-full rounded-xl border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-indigo-600 focus:outline-none focus:ring-2 focus:ring-indigo-100"
                    />
                  </div>
                </div>

                {/* Selector de medio de pago (3 opciones mutuamente excluyentes -> radios nativos) */}
                <fieldset className="space-y-2">
                  <legend className="text-xs font-semibold text-slate-700">
                    Método de pago (flujo simulado)
                  </legend>
                  <div className="grid grid-cols-3 gap-2">
                    {[
                      { id: "yape" as const, label: "Yape", accent: "border-purple-500 bg-purple-50 text-purple-900" },
                      { id: "plin" as const, label: "Plin", accent: "border-sky-500 bg-sky-50 text-sky-900" },
                      { id: "card" as const, label: "Tarjeta", accent: "border-indigo-500 bg-indigo-50 text-indigo-900" },
                    ].map((opt) => {
                      const active = paymentMethod === opt.id;
                      return (
                        <label
                          key={opt.id}
                          className={`flex min-h-[48px] cursor-pointer items-center justify-center gap-2 rounded-xl border px-3 py-2 text-sm font-semibold transition ${
                            active
                              ? opt.accent
                              : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                          }`}
                        >
                          <input
                            type="radio"
                            name="payment_method"
                            value={opt.id}
                            checked={active}
                            onChange={() => setPaymentMethod(opt.id)}
                            className="h-4 w-4 accent-indigo-600"
                          />
                          <span>{opt.label}</span>
                        </label>
                      );
                    })}
                  </div>
                </fieldset>

                {/* Detalle visual del medio de pago seleccionado */}
                {paymentMethod === "card" ? (
                  <div className="rounded-xl border border-slate-200 bg-slate-50 p-3.5 space-y-2.5">
                    <div className="flex items-center gap-2 text-xs font-semibold text-slate-700">
                      <CreditCard className="h-4 w-4 text-indigo-600" aria-hidden="true" />
                      <span>Pago con Visa / Mastercard (Simulación segura)</span>
                    </div>
                    <div>
                      <label htmlFor="cc-num" className="mb-1 block text-xs text-slate-600">
                        Número de tarjeta de prueba
                      </label>
                      <input
                        id="cc-num"
                        name="cc_number"
                        type="text"
                        inputMode="numeric"
                        autoComplete="cc-number"
                        maxLength={19}
                        value={cardLast4}
                        onChange={(e) => setCardLast4(e.target.value)}
                        placeholder="4557 •••• •••• 1234"
                        className="min-h-[46px] w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                      />
                    </div>
                  </div>
                ) : (
                  <div className="flex items-center gap-3.5 rounded-xl border border-slate-200 bg-slate-50 p-3.5">
                    <div className="flex h-16 w-16 shrink-0 items-center justify-center rounded-xl border border-dashed border-slate-300 bg-white text-slate-700">
                      <QrCode className="h-10 w-10" aria-hidden="true" />
                    </div>
                    <div className="text-xs text-slate-600 space-y-1">
                      <p className="font-semibold text-slate-900 flex items-center gap-1.5">
                        <Smartphone className="h-3.5 w-3.5 text-indigo-600" aria-hidden="true" />
                        {paymentMethod === "yape" ? "Yapea al instante" : "Plinea al instante"}
                      </p>
                      <p>
                        Destino:{" "}
                        <strong className="text-slate-900">
                          {merchant.whatsapp || merchant.phone || "+51 987 654 321"}
                        </strong>
                      </p>
                      <p className="text-[11px] text-slate-500">
                        Al confirmar se generará un código de pedido de demostración.
                      </p>
                    </div>
                  </div>
                )}

                <button
                  type="submit"
                  disabled={submitting}
                  className="inline-flex min-h-[50px] w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 px-5 py-3 text-sm font-bold text-white shadow-sm transition hover:bg-indigo-700 disabled:opacity-60"
                >
                  {submitting
                    ? "Procesando pago simulado..."
                    : `Confirmar pedido · ${formatPen(totalPen)}`}
                </button>
              </form>
            )}
          </div>
        </>
      )}
    </dialog>
  );
}
