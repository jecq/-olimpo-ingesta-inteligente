import Link from "next/link";
import { ArrowRight, Camera, LayoutDashboard, Lock, Sparkles } from "lucide-react";

export default function HomeV2Page() {
  return (
    <div className="mx-auto max-w-5xl px-4 py-8 space-y-8">
      <section className="overflow-hidden rounded-3xl bg-gradient-to-br from-indigo-950 via-indigo-900 to-slate-900 p-6 text-white shadow-xl sm:p-10">
        <div className="max-w-2xl space-y-4">
          <span className="inline-flex items-center gap-1.5 rounded-full bg-white/15 px-3 py-1 text-xs font-bold text-indigo-100">
            <Sparkles className="h-3.5 w-3.5 text-amber-300" aria-hidden="true" />
            OLIMPO-INGESTA-V2 · Arquitectura Desacoplada Zero-Trust
          </span>
          <h1 className="text-3xl font-extrabold tracking-tight sm:text-4xl">
            Ingesta Directa a R2, Tarjeta Digital Inteligente y{" "}
            <span className="text-emerald-300">Merchant CMS</span>
          </h1>
          <p className="text-sm leading-relaxed text-indigo-100/90 sm:text-base">
            Digitaliza tarjetas horizontales, verticales, flyers, catálogos Excel/CSV/PDF y fotos
            libres con diagnóstico de madurez en PEN, provisión firmada a Opti[NN] y bandeja
            antifraude Culqi + Yape/Plin.
          </p>
          <div className="flex flex-wrap gap-3 pt-2">
            <Link
              href="/upload"
              className="inline-flex min-h-[48px] items-center gap-2 rounded-2xl bg-white px-5 py-3 text-sm font-bold text-indigo-950 shadow hover:bg-indigo-50"
            >
              <Camera className="h-4 w-4" aria-hidden="true" />
              Ingesta Multi-Formato
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
            <Link
              href="/cms"
              className="inline-flex min-h-[48px] items-center gap-2 rounded-2xl border border-white/30 bg-white/10 px-5 py-3 text-sm font-bold text-white hover:bg-white/20"
            >
              <LayoutDashboard className="h-4 w-4" aria-hidden="true" />
              Panel del Dueño (CMS)
            </Link>
            <Link
              href="/login"
              className="inline-flex min-h-[48px] items-center gap-2 rounded-2xl border border-emerald-400/40 bg-emerald-500/20 px-5 py-3 text-sm font-bold text-emerald-100 hover:bg-emerald-500/30"
            >
              <Lock className="h-4 w-4" aria-hidden="true" />
              Sesión Google OAuth 2.0
            </Link>
          </div>
        </div>
      </section>
    </div>
  );
}
