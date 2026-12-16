"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import type { PendingAlertItem } from "@/types";

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export function AlertsPanel() {
  const [alerts, setAlerts] = useState<PendingAlertItem[]>([]);
  const [token, setToken] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const t = localStorage.getItem("token");
    setToken(t);
    if (!t) {
      setLoading(false);
      return;
    }
    fetch(`${BASE}/api/v1/alerts/pending`, {
      headers: { Authorization: `Bearer ${t}` },
      cache: "no-store",
    })
      .then((r) => (r.ok ? r.json() : []))
      .then((data: PendingAlertItem[]) => setAlerts(data.slice(0, 5)))
      .catch(() => setAlerts([]))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
      <div className="mb-3 flex items-center justify-between">
        <h3 className="text-sm font-semibold text-white">Alertas</h3>
        {alerts.length > 0 && (
          <span className="rounded-full bg-indigo-600 px-2 py-0.5 text-[10px] font-bold text-white">
            {alerts.length}
          </span>
        )}
      </div>

      {!token && (
        <p className="text-xs text-zinc-500">
          <Link href="/login" className="text-indigo-400 hover:underline">
            Inicia sesión
          </Link>{" "}
          para ver tus alertas.
        </p>
      )}

      {token && loading && (
        <p className="text-xs text-zinc-600">Cargando…</p>
      )}

      {token && !loading && alerts.length === 0 && (
        <p className="text-xs text-zinc-500">Sin alertas nuevas.</p>
      )}

      {alerts.length > 0 && (
        <div className="space-y-2">
          {alerts.map((a) => (
            <div
              key={a.id}
              className={`rounded-lg border p-2.5 text-xs ${
                a.sent_at
                  ? "border-zinc-800 text-zinc-500"
                  : "border-indigo-900/60 bg-indigo-950/20 text-zinc-300"
              }`}
            >
              <p className="line-clamp-2 leading-snug">
                {a.summary ?? `Partido #${a.game_id}`}
              </p>
              {!a.sent_at && (
                <span className="mt-1 block font-semibold text-indigo-400">
                  Nueva
                </span>
              )}
            </div>
          ))}
          <Link
            href="/alertas"
            className="block pt-1 text-center text-xs text-indigo-400 hover:underline"
          >
            Ver todas →
          </Link>
        </div>
      )}
    </div>
  );
}
