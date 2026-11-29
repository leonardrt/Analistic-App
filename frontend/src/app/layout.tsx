import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Analistic — Sports Analytics",
  description:
    "Análisis estadístico de partidos NBA y MLB. Las probabilidades son estimaciones, no garantías de resultado.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="es" className="dark">
      <body className="min-h-screen bg-surface-950 text-zinc-100 antialiased">
        <header className="border-b border-zinc-800 bg-surface-900/80 backdrop-blur">
          <div className="mx-auto flex max-w-5xl items-center justify-between px-4 py-3">
            <a href="/" className="flex items-center gap-2">
              <span className="text-lg font-black tracking-tight text-white">
                Analistic
              </span>
              <span className="rounded bg-indigo-600 px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-white">
                BETA
              </span>
            </a>
            <nav className="flex items-center gap-4 text-sm text-zinc-400">
              <a href="/" className="hover:text-white">NBA</a>
              <a href="/mlb" className="hover:text-white">MLB</a>
              <a href="/soccer" className="hover:text-white">Soccer</a>
              <a href="/nfl" className="hover:text-white">NFL</a>
              <a href="/rankings" className="hover:text-white">Rankings</a>
              <a href="/alertas" className="hover:text-white">Alertas</a>
              <a
                href="/login"
                className="rounded border border-zinc-700 px-3 py-1 text-xs text-zinc-300 hover:border-indigo-500 hover:text-white"
              >
                Acceder
              </a>
            </nav>
          </div>
        </header>
        <main className="mx-auto max-w-5xl px-4 py-8">{children}</main>
        <footer className="mt-16 border-t border-zinc-800 py-6 text-center text-xs text-zinc-600">
          Analistic · Las probabilidades son estimaciones estadísticas.
          No constituyen consejo de apuesta ni garantía de resultado.
        </footer>
      </body>
    </html>
  );
}
