"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Camera, Layers } from "lucide-react";

export function Navbar() {
  const pathname = usePathname();

  return (
    <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/90 backdrop-blur-md">
      <div className="mx-auto flex h-16 max-w-5xl items-center justify-between px-4">
        <Link
          href="/"
          className="flex items-center gap-2.5 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600 rounded-lg"
        >
          <img
            src="/eolimpo-logo.png"
            alt="Logo Olimpo Enterprise"
            width={40}
            height={40}
            className="h-10 w-10 shrink-0 object-contain"
          />
          <div className="leading-tight">
            <span className="block text-sm font-bold tracking-tight text-slate-900">
              Olimpo Ingesta
            </span>
            <span className="block text-[11px] font-medium text-indigo-600">
              eOlimpo Enterprise
            </span>
          </div>
        </Link>

        <nav aria-label="Navegación principal" className="flex items-center gap-2">
          <Link
            href="/"
            className={`inline-flex min-h-[42px] items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium transition ${
              pathname === "/"
                ? "bg-slate-100 text-slate-900"
                : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
            }`}
          >
            <Layers className="h-4 w-4" aria-hidden="true" />
            <span className="hidden sm:inline">Tarjetas</span>
          </Link>

          <Link
            href="/upload"
            className={`inline-flex min-h-[42px] items-center gap-1.5 rounded-xl px-4 py-2 text-sm font-semibold shadow-sm transition ${
              pathname === "/upload"
                ? "bg-indigo-700 text-white"
                : "bg-indigo-600 text-white hover:bg-indigo-700"
            }`}
          >
            <Camera className="h-4 w-4" aria-hidden="true" />
            <span>Escanear Tarjeta</span>
          </Link>
        </nav>
      </div>
    </header>
  );
}
