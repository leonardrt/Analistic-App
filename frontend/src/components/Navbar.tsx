"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";

const SPORTS = [
  { key: "nba", label: "NBA" },
  { key: "mlb", label: "MLB" },
  { key: "soccer", label: "Fútbol" },
  { key: "nfl", label: "NFL" },
] as const;

const NAV_LINKS = [
  { label: "Rankings", href: "/rankings" },
  { label: "Validación", href: "/validacion" },
  { label: "Alertas", href: "/alertas" },
];

export function Navbar() {
  const searchParams = useSearchParams();
  const activeSport = searchParams.get("sport") ?? "nba";

  const today = new Date().toLocaleDateString("es-DO", {
    month: "short",
    day: "numeric",
    timeZone: "America/Santo_Domingo",
  });

  return (
    <header className="flex h-14 flex-shrink-0 items-center justify-between border-b border-zinc-800 bg-surface-900/80 px-6 backdrop-blur">
      {/* Sport tabs */}
      <div className="flex items-center gap-1">
        {SPORTS.map(({ key, label }) => {
          const isActive = activeSport === key;
          return (
            <Link
              key={key}
              href={`/?sport=${key}`}
              className={`rounded-md px-3 py-1.5 text-sm font-medium transition ${
                isActive
                  ? "bg-indigo-600 text-white"
                  : "text-zinc-400 hover:bg-zinc-800 hover:text-white"
              }`}
            >
              {label}
            </Link>
          );
        })}
        <span className="mx-2 text-zinc-700">|</span>
        {NAV_LINKS.map(({ label, href }) => (
          <Link
            key={label}
            href={href}
            className="rounded-md px-3 py-1.5 text-sm text-zinc-400 transition hover:bg-zinc-800 hover:text-white"
          >
            {label}
          </Link>
        ))}
      </div>

      {/* Right: date + login */}
      <div className="flex items-center gap-4">
        <span className="text-xs capitalize text-zinc-500">{today}</span>
        <Link
          href="/login"
          className="rounded border border-zinc-700 px-3 py-1 text-xs text-zinc-300 transition hover:border-indigo-500 hover:text-white"
        >
          Acceder
        </Link>
      </div>
    </header>
  );
}
