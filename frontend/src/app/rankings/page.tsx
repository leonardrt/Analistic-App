import { getRankings } from "@/lib/api";
import type { RankingEntry, RankingsOut } from "@/types";

export const revalidate = 300; // revalidar cada 5 min

// ── Helpers ──────────────────────────────────────────────────────────────────

function fmtElo(elo: number | null): string {
  if (elo === null) return "—";
  return elo.toFixed(1);
}

function fmtDate(iso: string | null): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("es-DO", {
    timeZone: "America/Santo_Domingo",
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

// ── Barra visual proporcional al ELO ─────────────────────────────────────────

function EloBar({ elo, min, max }: { elo: number; min: number; max: number }) {
  const spread = Math.max(max - min, 1);
  const pct = Math.round(((elo - min) / spread) * 100);
  return (
    <div className="h-1.5 w-24 overflow-hidden rounded-full bg-zinc-700">
      <div
        className="h-full rounded-full bg-indigo-500"
        style={{ width: `${pct}%` }}
      />
    </div>
  );
}

// ── Fila de la tabla ──────────────────────────────────────────────────────────

function RankRow({
  entry,
  minElo,
  maxElo,
}: {
  entry: RankingEntry;
  minElo: number;
  maxElo: number;
}) {
  const isPending = entry.elo === null;

  return (
    <tr className="border-b border-zinc-800 transition hover:bg-zinc-800/40">
      {/* Posición */}
      <td className="py-3 pl-4 pr-2 text-right text-sm font-mono text-zinc-500 w-10">
        {isPending ? (
          <span className="text-zinc-700">—</span>
        ) : (
          <span className={entry.rank === 1 ? "font-bold text-indigo-400" : ""}>
            {entry.rank}
          </span>
        )}
      </td>

      {/* Equipo */}
      <td className="px-4 py-3">
        <div className="flex items-center gap-3">
          <span className="w-10 text-sm font-black text-white">
            {entry.abbreviation}
          </span>
          <div>
            <p className="text-sm text-zinc-200">{entry.full_name}</p>
            <p className="text-xs text-zinc-500">
              {entry.conference ?? "—"} · {entry.division ?? "—"}
            </p>
          </div>
        </div>
      </td>

      {/* ELO + barra */}
      <td className="px-4 py-3">
        {isPending ? (
          <span className="rounded-full bg-zinc-800 px-2 py-0.5 text-xs text-zinc-500">
            Pendiente
          </span>
        ) : (
          <div className="flex flex-col gap-1.5">
            <span className="font-mono text-sm font-semibold text-white">
              {fmtElo(entry.elo)}
            </span>
            <EloBar elo={entry.elo!} min={minElo} max={maxElo} />
          </div>
        )}
      </td>

      {/* Partidos procesados */}
      <td className="hidden px-4 py-3 text-center text-sm text-zinc-400 sm:table-cell">
        {entry.games_played ?? "—"}
      </td>

      {/* Última actualización */}
      <td className="hidden px-4 py-3 text-xs text-zinc-500 lg:table-cell">
        {fmtDate(entry.updated_at)}
      </td>
    </tr>
  );
}

// ── Página principal ──────────────────────────────────────────────────────────

export default async function RankingsPage() {
  let data: RankingsOut | null = null;
  let error: string | null = null;

  try {
    data = await getRankings();
  } catch {
    error = "No se pudo cargar el ranking. Verifica que el backend esté corriendo.";
  }

  // Rango ELO para la barra proporcional (solo equipos con ELO)
  const eloValues = data?.entries
    .filter((e) => e.elo !== null)
    .map((e) => e.elo as number) ?? [];
  const minElo = eloValues.length ? Math.min(...eloValues) : 1400;
  const maxElo = eloValues.length ? Math.max(...eloValues) : 1700;

  const generatedAt = data
    ? new Date(data.generated_at).toLocaleString("es-DO", {
        timeZone: "America/Santo_Domingo",
        weekday: "short",
        day: "2-digit",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      })
    : null;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-3xl font-black text-white">Ranking Elo</h1>
          <p className="mt-1 text-sm text-zinc-400">
            Los 30 equipos NBA ordenados por el Elo base que usa el modelo{" "}
            <code className="rounded bg-zinc-800 px-1 py-0.5 text-xs text-indigo-400">
              elo_v1
            </code>{" "}
            para calcular pronósticos.
            {data && (
              <span className="ml-2 text-zinc-500">
                Temporada {data.season}/{data.season + 1}
              </span>
            )}
          </p>
        </div>

        {data?.is_provisional && (
          <div className="flex items-center gap-2 rounded-lg border border-amber-700 bg-amber-900/20 px-3 py-2 text-xs text-amber-400">
            <span className="size-2 rounded-full bg-amber-400" />
            Ranking provisional —{" "}
            {data.teams_with_elo}/{data.total_teams} equipos con Elo
          </div>
        )}
      </div>

      {/* Error */}
      {error && (
        <div className="rounded-xl border border-red-800 bg-red-950/40 p-4 text-sm text-red-400">
          {error}
        </div>
      )}

      {/* Nota sobre localía */}
      {data && !error && (
        <div className="rounded-lg border border-zinc-700 bg-zinc-800/30 px-4 py-3 text-xs text-zinc-500">
          <strong className="text-zinc-400">Elo base vs ventaja de localía:</strong>{" "}
          el ranking ordena por Elo sin modificadores. Al pronosticar un partido, el
          modelo suma +100 pts al equipo local — por eso PHI ({fmtElo(data.entries.find(e => e.abbreviation === "PHI")?.elo ?? null)}) puede
          salir favorito cuando recibe a BOS ({fmtElo(data.entries.find(e => e.abbreviation === "BOS")?.elo ?? null)}) en casa,
          aunque BOS esté más arriba en este ranking.
        </div>
      )}

      {/* Tabla */}
      {data && (
        <div className="overflow-hidden rounded-2xl border border-zinc-700">
          <table className="w-full text-left">
            <thead>
              <tr className="border-b border-zinc-700 bg-zinc-800/60 text-xs uppercase tracking-wider text-zinc-500">
                <th className="py-3 pl-4 pr-2 text-right w-10">#</th>
                <th className="px-4 py-3">Equipo</th>
                <th className="px-4 py-3">Elo</th>
                <th className="hidden px-4 py-3 text-center sm:table-cell">GP</th>
                <th className="hidden px-4 py-3 lg:table-cell">Actualizado (SDQ)</th>
              </tr>
            </thead>
            <tbody>
              {data.entries.map((entry) => (
                <RankRow
                  key={entry.team_id}
                  entry={entry}
                  minElo={minElo}
                  maxElo={maxElo}
                />
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Footer info */}
      {generatedAt && (
        <p className="text-center text-xs text-zinc-600">
          Datos generados: {generatedAt} · La ventaja de jugar en casa (+100 Elo)
          se aplica solo al comparar dos equipos en un partido.
        </p>
      )}
    </div>
  );
}
