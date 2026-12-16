import type { Metadata } from "next";
import { Suspense } from "react";
import "./globals.css";
import { Sidebar } from "@/components/Sidebar";
import { Navbar } from "@/components/Navbar";

export const metadata: Metadata = {
  title: "Analistic — Sports Analytics",
  description:
    "Análisis estadístico de partidos NBA y MLB. Las probabilidades son estimaciones, no garantías de resultado.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="es" className="dark">
      <body className="flex h-screen overflow-hidden bg-surface-950 text-zinc-100 antialiased">
        <Sidebar />
        <div className="flex min-h-0 flex-1 flex-col">
          <Suspense
            fallback={
              <div className="h-14 flex-shrink-0 border-b border-zinc-800 bg-surface-900/80" />
            }
          >
            <Navbar />
          </Suspense>
          <main className="flex-1 overflow-y-auto px-6 py-6">{children}</main>
        </div>
      </body>
    </html>
  );
}
