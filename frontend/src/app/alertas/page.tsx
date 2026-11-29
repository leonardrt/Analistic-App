"use client";

import { useEffect, useState } from "react";
import type { AlertPreference, PendingAlertItem } from "@/types";

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

async function apiFetch<T>(
  path: string,
  token: string,
  options?: RequestInit
): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
      ...(options?.headers ?? {}),
    },
    cache: "no-store",
  });
  if (!res.ok) throw new Error(`${res.status}`);
  if (res.status === 204) return undefined as T;
  return res.json();
}

export default function AlertasPage() {
  const [token, setToken] = useState<string | null>(null);
  const [preferences, setPreferences] = useState<AlertPreference[]>([]);
  const [pending, setPending] = useState<PendingAlertItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Form state
  const [sport, setSport] = useState("all");
  const [minConf, setMinConf] = useState("high");
  const [creating, setCreating] = useState(false);

  useEffect(() => {
    const t = localStorage.getItem("token");
    setToken(t);
    if (!t) {
      setLoading(false);
      return;
    }
    Promise.all([
      apiFetch<AlertPreference[]>("/api/v1/alerts/preferences", t),
      apiFetch<PendingAlertItem[]>("/api/v1/alerts/pending", t),
    ])
      .then(([prefs, alerts]) => {
        setPreferences(prefs);
        setPending(alerts);
      })
      .catch(() => setError("Error cargando alertas"))
      .finally(() => setLoading(false));
  }, []);

  async function createPreference() {
    if (!token) return;
    setCreating(true);
    try {
      const pref = await apiFetch<AlertPreference>("/api/v1/alerts/preferences", token, {
        method: "POST",
        body: JSON.stringify({ sport, min_confidence: minConf }),
      });
      setPreferences((prev) => [pref, ...prev]);
    } catch {
      setError("Error al crear la preferencia.");
    } finally {
      setCreating(false);
    }
  }

  async function deletePreference(id: number) {
    if (!token) return;
    await apiFetch(`/api/v1/alerts/preferences/${id}`, token, { method: "DELETE" });
    setPreferences((prev) => prev.filter((p) => p.id !== id));
  }

  if (!token) {
    return (
      <div className="mt-16 text-center">
        <p className="text-zinc-400">
          Debes{" "}
          <a href="/login" className="text-indigo-400 hover:underline">
            iniciar sesión
          </a>{" "}
          para configurar alertas.
        </p>
      </div>
    );
  }

  if (loading) return <p className="text-zinc-500">Cargando alertas…</p>;

  return (
    <div className="space-y-10">
      <h1 className="text-3xl font-black text-white">Sistema de Alertas</h1>

      {error && (
        <div className="rounded border border-red-800 bg-red-950/40 p-3 text-sm text-red-400">
          {error}
        </div>
      )}

      {/* Create preference */}
      <section className="rounded-xl border border-zinc-800 bg-zinc-900/50 p-6">
        <h2 className="mb-4 text-lg font-bold text-white">Nueva preferencia</h2>
        <div className="flex flex-wrap gap-4">
          <div>
            <label className="mb-1 block text-xs text-zinc-400">Deporte</label>
            <select
              value={sport}
              onChange={(e) => setSport(e.target.value)}
              className="rounded border border-zinc-700 bg-zinc-800 px-3 py-1.5 text-sm text-white"
            >
              {["all", "nba", "mlb", "soccer", "nfl"].map((s) => (
                <option key={s} value={s}>
                  {s.toUpperCase()}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs text-zinc-400">Confianza mínima</label>
            <select
              value={minConf}
              onChange={(e) => setMinConf(e.target.value)}
              className="rounded border border-zinc-700 bg-zinc-800 px-3 py-1.5 text-sm text-white"
            >
              {["low", "medium", "high"].map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>
          <div className="flex items-end">
            <button
              onClick={createPreference}
              disabled={creating}
              className="rounded bg-indigo-600 px-4 py-1.5 text-sm font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
            >
              {creating ? "Creando…" : "Crear alerta"}
            </button>
          </div>
        </div>
      </section>

      {/* Active preferences */}
      <section>
        <h2 className="mb-3 text-lg font-bold text-white">
          Preferencias activas{" "}
          <span className="text-sm font-normal text-zinc-500">({preferences.length})</span>
        </h2>
        {preferences.length === 0 ? (
          <p className="text-sm text-zinc-500">
            Ninguna. Crea una preferencia para recibir alertas.
          </p>
        ) : (
          <div className="space-y-2">
            {preferences.map((p) => (
              <div
                key={p.id}
                className="flex items-center justify-between rounded border border-zinc-800 bg-zinc-900 px-4 py-3"
              >
                <div className="flex gap-3 text-sm">
                  <span className="rounded bg-indigo-900/50 px-2 py-0.5 text-indigo-300">
                    {p.sport.toUpperCase()}
                  </span>
                  <span className="text-zinc-300">Confianza ≥ {p.min_confidence}</span>
                </div>
                <button
                  onClick={() => deletePreference(p.id)}
                  className="text-xs text-zinc-600 hover:text-red-400"
                >
                  Eliminar
                </button>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Pending alerts */}
      <section>
        <h2 className="mb-3 text-lg font-bold text-white">
          Alertas generadas{" "}
          <span className="text-sm font-normal text-zinc-500">({pending.length})</span>
        </h2>
        {pending.length === 0 ? (
          <p className="text-sm text-zinc-500">
            Ninguna alerta todavía. Las alertas se generan al calcular nuevas predicciones.
          </p>
        ) : (
          <div className="space-y-2">
            {pending.map((a) => (
              <div
                key={a.id}
                className={`rounded border px-4 py-3 text-sm ${
                  a.sent_at
                    ? "border-zinc-800 bg-zinc-900/30 text-zinc-500"
                    : "border-indigo-800 bg-indigo-950/30 text-zinc-300"
                }`}
              >
                <p>{a.summary ?? `Partido #${a.game_id} — ${a.alert_reason}`}</p>
                <p className="mt-0.5 text-xs text-zinc-600">
                  {new Date(a.created_at).toLocaleString("es")}
                  {a.sent_at && " · Leída"}
                </p>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
