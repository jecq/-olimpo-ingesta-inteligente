"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Camera, LayoutDashboard, LogIn, LogOut, ShieldCheck } from "lucide-react";
import { clearGoogleSession, loadGoogleSession, type GoogleSession } from "@/lib/auth";

export function Navbar() {
  const [session, setSession] = useState<GoogleSession | null>(null);

  useEffect(() => {
    setSession(loadGoogleSession());
    const onStorage = () => setSession(loadGoogleSession());
    window.addEventListener("storage", onStorage);
    window.addEventListener("olimpo-auth-changed", onStorage);
    return () => {
      window.removeEventListener("storage", onStorage);
      window.removeEventListener("olimpo-auth-changed", onStorage);
    };
  }, []);

  const handleLogout = () => {
    clearGoogleSession();
    setSession(null);
    window.dispatchEvent(new Event("olimpo-auth-changed"));
  };

  return (
    <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-3 px-4">
        <Link href="/" className="flex items-center gap-2.5 font-extrabold text-slate-900">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-950 text-amber-300 shadow-sm">
            <ShieldCheck className="h-5 w-5" aria-hidden="true" />
          </span>
          <div className="leading-tight">
            <span className="block text-sm font-extrabold tracking-tight">Olimpo Ingesta v2</span>
            <span className="block text-[11px] font-medium text-slate-500">
              eOlimpo Enterprise · Zero-Trust
            </span>
          </div>
        </Link>

        <nav className="flex items-center gap-2 text-xs font-bold">
          <Link
            href="/upload"
            className="inline-flex min-h-[40px] items-center gap-1.5 rounded-xl bg-indigo-600 px-3 py-2 text-white shadow-sm hover:bg-indigo-700"
          >
            <Camera className="h-4 w-4" aria-hidden="true" />
            <span className="hidden sm:inline">Subir Activo</span>
          </Link>

          <Link
            href="/cms"
            className="inline-flex min-h-[40px] items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-slate-700 hover:bg-slate-100"
          >
            <LayoutDashboard className="h-4 w-4" aria-hidden="true" />
            <span className="hidden sm:inline">CMS Dueño</span>
          </Link>

          {session ? (
            <button
              type="button"
              onClick={handleLogout}
              title={`Sesión: ${session.email}`}
              className="inline-flex min-h-[40px] items-center gap-1.5 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-slate-700 hover:bg-slate-100"
            >
              <LogOut className="h-4 w-4 text-rose-600" aria-hidden="true" />
              <span className="hidden md:inline max-w-[140px] truncate">{session.email}</span>
            </button>
          ) : (
            <Link
              href="/login"
              className="inline-flex min-h-[40px] items-center gap-1.5 rounded-xl border border-indigo-200 bg-indigo-50 px-3 py-2 text-indigo-700 hover:bg-indigo-100"
            >
              <LogIn className="h-4 w-4" aria-hidden="true" />
              <span>Ingresar</span>
            </Link>
          )}
        </nav>
      </div>
    </header>
  );
}
