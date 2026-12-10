"use client";

import { useEffect, useId, useRef, useState } from "react";
import { AlertCircle, CheckCircle2, ShieldAlert, X } from "lucide-react";
import { formatPen, verifyManualPayment } from "@/lib/api";
import type { CmsPaymentItem } from "@/types/v2";

interface VoucherVerifyDialogProps {
  payment: CmsPaymentItem | null;
  idToken: string;
  onClose: () => void;
  onApproved: (updated: CmsPaymentItem) => void;
}

export function VoucherVerifyDialog({
  payment,
  idToken,
  onClose,
  onApproved,
}: VoucherVerifyDialogProps) {
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const [auditNotes, setAuditNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const headingId = useId();
  const notesId = useId();

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;

    if (payment) {
      setAuditNotes("");
      setError(null);
      if (!dialog.open) {
        dialog.showModal();
      }
    } else if (dialog.open) {
      dialog.close();
    }
  }, [payment]);

  // Fallback ligero de light-dismiss para navegadores sin HTMLDialogElement.prototype.closedBy
  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog || "closedBy" in HTMLDialogElement.prototype) return;

    let pressedOutside = false;
    const isOutside = (e: PointerEvent) => {
      const r = dialog.getBoundingClientRect();
      return (
        e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom
      );
    };

    const onDown = (e: PointerEvent) => {
      pressedOutside = isOutside(e);
    };
    const onUp = (e: PointerEvent) => {
      if (pressedOutside && isOutside(e)) {
        dialog.close();
      }
    };

    dialog.addEventListener("pointerdown", onDown);
    dialog.addEventListener("pointerup", onUp);
    return () => {
      dialog.removeEventListener("pointerdown", onDown);
      dialog.removeEventListener("pointerup", onUp);
    };
  }, []);

  const handleApprove = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!payment) return;
    setSubmitting(true);
    setError(null);
    try {
      const updated = await verifyManualPayment(idToken, payment.payment_id, auditNotes.trim());
      onApproved(updated);
      dialogRef.current?.close();
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo aprobar el comprobante.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={headingId}
      onClose={onClose}
      {...({ closedby: "any" } as Record<string, string>)}
      className="w-full max-w-lg rounded-3xl border border-slate-200 bg-white p-0 shadow-2xl"
    >
      {payment && (
        <div className="p-6 space-y-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <span className="text-[11px] font-bold uppercase tracking-wide text-indigo-600">
                Revisión Antifraude · {payment.method}
              </span>
              <h1 id={headingId} className="text-lg font-extrabold text-slate-900">
                Validar Comprobante ({formatPen(payment.amount_pen)})
              </h1>
            </div>
            <button
              type="button"
              onClick={() => dialogRef.current?.close()}
              aria-label="Cerrar diálogo de revisión"
              className="rounded-xl p-2 text-slate-500 hover:bg-slate-100"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>

          {payment.voucher_presigned_url ? (
            <div className="flex h-64 w-full items-center justify-center rounded-2xl bg-slate-900 p-3">
              <img
                src={payment.voucher_presigned_url}
                alt="Comprobante privado Yape o Plin"
                className="object-contain h-auto w-auto max-h-full max-w-full rounded-lg"
              />
            </div>
          ) : (
            <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4 text-xs text-slate-600">
              Sin imagen de voucher adjunta.
            </div>
          )}

          <div className="rounded-2xl bg-slate-50 p-3 text-xs space-y-1 text-slate-700">
            <p>
              <strong>Estado actual:</strong> {payment.status}
            </p>
            {payment.operation_hash && (
              <p className="font-mono text-[11px] break-all">
                <strong>SHA-256 único:</strong> {payment.operation_hash}
              </p>
            )}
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

          {payment.status === "PENDING_MANUAL_REVIEW" ? (
            <form onSubmit={handleApprove} className="space-y-3">
              <div className="space-y-1">
                <label htmlFor={notesId} className="block text-xs font-bold text-slate-700">
                  Nota de confirmación en app Yape/Plin (opcional)
                </label>
                <input
                  id={notesId}
                  name="audit_notes"
                  type="text"
                  value={auditNotes}
                  onChange={(e) => setAuditNotes(e.target.value)}
                  placeholder="Abono verificado en app del negocio"
                  className="min-h-[44px] w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>

              <div className="flex justify-end gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => dialogRef.current?.close()}
                  className="min-h-[44px] rounded-xl border border-slate-200 px-4 py-2 text-xs font-bold text-slate-700 hover:bg-slate-50"
                >
                  Cancelar
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="inline-flex min-h-[44px] items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-bold text-white hover:bg-emerald-700 disabled:opacity-60"
                >
                  <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                  {submitting ? "Confirmando..." : "Aprobar (VERIFIED_MANUAL_HASH)"}
                </button>
              </div>
            </form>
          ) : (
            <div className="flex items-center justify-between rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-900">
              <span className="inline-flex items-center gap-1.5 font-bold">
                <ShieldAlert className="h-4 w-4 text-emerald-600" aria-hidden="true" />
                Estado finalizado: {payment.status}
              </span>
              <button
                type="button"
                onClick={() => dialogRef.current?.close()}
                className="font-bold underline"
              >
                Cerrar
              </button>
            </div>
          )}
        </div>
      )}
    </dialog>
  );
}
