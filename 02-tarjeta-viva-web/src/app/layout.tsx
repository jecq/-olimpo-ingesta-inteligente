import type { Metadata, Viewport } from "next";
import { Navbar } from "@/components/Navbar";
import "./globals.css";

export const metadata: Metadata = {
  title: "Olimpo Ingesta Inteligente | Tarjeta Viva & Mini-Tienda",
  description:
    "Digitalización inteligente de tarjetas de negocio con visión por computador, Gemini 2.5 Flash y enrutamiento al ecosistema eOlimpo Enterprise.",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#3730a3",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="es">
      <body className="min-h-screen flex flex-col">
        <Navbar />
        <main className="flex-1">{children}</main>
        <footer className="border-t border-slate-200 bg-white py-5 text-center text-xs text-slate-500">
          <div className="mx-auto max-w-5xl px-4">
            eOlimpo Enterprise · Olimpo Ingesta Inteligente MVP · Tarjeta Viva + Mini-Tienda
          </div>
        </footer>
      </body>
    </html>
  );
}
