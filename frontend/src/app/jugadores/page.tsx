"use client";

import { useState, useEffect, useCallback } from "react";
import Link from "next/link";
import { getPlayers } from "@/lib/api";
import type { PlayerListItem } from "@/types";

const AVAILABILITY_BADGE: Record<string, string> = {
  available: "bg-green-900 text-green-300",
  questionable: "bg-yellow-900 text-yellow-300",
  doubtful: "bg-orange-900 text-orange-300",
  out: "bg-red-900 text-red-300",
  unknown: "bg-zinc-800 text-zinc-400",
};

export default function JugadoresPage() {
  const [query, setQuery] = useState("");
  const [players, setPlayers] = useState<PlayerListItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [searched, setSearched] = useState(false);

  const search = useCallback(async (name: string) => {
    if (!name.trim() && name.length < 2) return;
    setLoading(true);
    setSearched(true);
    try {
      const results = await getPlayers({ name: name.trim(), limit: 50 });
      setPlayers(results);
    } catch {
      setPlayers([]);
    } finally {
      setLoading(false);
    }
  }, []);

  // Debounce search
  useEffect(() => {
    if (query.length < 2) {
      setPlayers([]);
      setSearched(false);
      return;
    }
    const timer = setTimeout(() => search(query), 400);
    return () => clearTimeout(timer);
  }, [query, search]);

  return (
    <div className="max-w-4xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-zinc-100">Jugadores NBA</h1>
        <p className="text-sm text-zinc-500 mt-1">
          Búsqueda por nombre. Stats de la temporada 2026-27.
        </p>
      </div>

      {/* Search input */}
      <div className="relative">
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Nombre del jugador..."
          className="w-full rounded-lg border border-zinc-700 bg-zinc-900 px-4 py-3 text-zinc-100 placeholder-zinc-500 focus:border-indigo-500 focus:outline-none"
        />
        {loading && (
          <div className="absolute right-4 top-3.5 h-5 w-5 animate-spin rounded-full border-2 border-zinc-600 border-t-indigo-400" />
        )}
      </div>

      {/* Results */}
      {searched && !loading && players.length === 0 && (
        <p className="text-zinc-500 text-sm">Sin resultados para &ldquo;{query}&rdquo;.</p>
      )}

      {players.length > 0 && (
        <div className="rounded-lg border border-zinc-800 overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-zinc-900 text-zinc-400 text-xs uppercase">
              <tr>
                <th className="px-4 py-3 text-left">Jugador</th>
                <th className="px-4 py-3 text-left">Equipo</th>
                <th className="px-4 py-3 text-right">GP</th>
                <th className="px-4 py-3 text-right">PTS</th>
                <th className="px-4 py-3 text-right">AST</th>
                <th className="px-4 py-3 text-right">REB</th>
                <th className="px-4 py-3 text-left">Estado</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-800">
              {players.map((p) => {
                const s = p.current_season_stats;
                const avStatus = p.availability?.status ?? "unknown";
                return (
                  <tr
                    key={p.id}
                    className="hover:bg-zinc-800/50 transition-colors"
                  >
                    <td className="px-4 py-3">
                      <Link
                        href={`/jugadores/${p.id}`}
                        className="font-medium text-zinc-100 hover:text-indigo-400 transition-colors"
                      >
                        {p.first_name} {p.last_name}
                      </Link>
                      {p.position && (
                        <span className="ml-1.5 text-xs text-zinc-500"> {p.position}</span>
                      )}
                      {!p.id_verified && (
                        <span
                          className="ml-2 text-xs text-yellow-500"
                          title="ID no verificado entre fuentes BDL y nba_api"
                        >
                          ⚠
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-zinc-300">
                      {p.current_team_abbr ?? "—"}
                    </td>
                    <td className="px-4 py-3 text-right text-zinc-300">
                      {s?.games_played ?? "—"}
                    </td>
                    <td className="px-4 py-3 text-right text-zinc-300">
                      {s?.pts_per_game?.toFixed(1) ?? "—"}
                    </td>
                    <td className="px-4 py-3 text-right text-zinc-300">
                      {s?.ast_per_game?.toFixed(1) ?? "—"}
                    </td>
                    <td className="px-4 py-3 text-right text-zinc-300">
                      {s?.reb_per_game?.toFixed(1) ?? "—"}
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`inline-block rounded px-2 py-0.5 text-xs font-medium ${AVAILABILITY_BADGE[avStatus]}`}
                      >
                        {avStatus === "unknown" ? "—" : avStatus}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {!searched && (
        <p className="text-zinc-600 text-sm">
          Escribe al menos 2 caracteres para buscar.
        </p>
      )}
    </div>
  );
}
