import Link from "next/link";
import type { RecentPrediction } from "@/types";

interface Props {
  predictions: RecentPrediction[];
  sport: string;
}

function brierColor(score: number) {
  if (score < 0.18) return "text-emerald-400";
  if (score < 0.24) return "text-amber-400";
  return "text-red-400";
}

function pct(n: number | null) {
  if (n == null) return "—";
  return `${Math.round(n * 100)}%`;
}

export function HistoricalTable({ predictions, sport }: Props) {
  return (
    <div className="rounded-xl border border-zinc-800 bg-zinc-900/60">
      <div className="flex items-center justify-between border-b border-zinc-800 px-5 py-3">
        <p className="text-sm font-semibold text-white">Historial de predicciones</p>
        <span className="text-xs text-zinc-500">
          {sport.toUpperCase()} · solo pre-partido
        </span>
      </div>

      {predictions.length === 0 ? (
        <div className="p-6 text-center">
          <p className="text-sm text-zinc-500">Sin predicciones resueltas aún.</p>
          <p className="mt-1 text-xs text-zinc-600">
            Las métricas aparecerán cuando haya partidos finalizados con pronóstico emitido
            antes del inicio.
          </p>
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-zinc-800">
                <th className="px-4 py-3 text-left text-xs font-medium text-zinc-500">
                  Partido
                </th>
                <th className="px-4 py-3 text-right text-xs font-medium text-zinc-500">
                  Resultado
                </th>
                <th className="px-4 py-3 text-right text-xs font-medium text-zinc-500">
                  Prob. local
                </th>
                <th className="px-4 py-3 text-right text-xs font-medium text-zinc-500">
                  Confianza
                </th>
                <th className="px-4 py-3 text-right text-xs font-medium text-zinc-500">
                  Brier
                </th>
                <th className="px-4 py-3 text-right text-xs font-medium text-zinc-500">
                  Modelo
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-800/60">
              {predictions.map((p) => {
                const g = p.game;
                const date = new Date(g.scheduled_at).toLocaleDateString("es-DO", {
                  month: "short",
                  day: "numeric",
                  timeZone: "America/Santo_Domingo",
                });
                const homeWon =
                  g.home_score != null &&
                  g.away_score != null &&
                  g.home_score > g.away_score;

                const confLabel =
                  p.confidence === "high"
                    ? "Alta"
                    : p.confidence === "medium"
                    ? "Media"
                    : p.confidence === "low"
                    ? "Baja"
                    : "—";
                const confColor =
                  p.confidence === "high"
                    ? "text-emerald-400"
                    : p.confidence === "medium"
                    ? "text-amber-400"
                    : "text-zinc-500";

                return (
                  <tr key={p.id} className="hover:bg-zinc-800/30">
                    <td className="px-4 py-3">
                      <Link
                        href={`/games/${g.id}`}
                        className="hover:text-indigo-400"
                      >
                        <span className="font-semibold text-white">
                          {g.home_team.abbreviation}
                        </span>
                        <span className="mx-1 text-zinc-600">vs</span>
                        <span className="text-zinc-300">
                          {g.away_team.abbreviation}
                        </span>
                        <span className="ml-2 text-xs text-zinc-600">{date}</span>
                      </Link>
                    </td>
                    <td className="px-4 py-3 text-right">
                      {g.home_score != null && g.away_score != null ? (
                        <span className="font-mono text-zinc-300">
                          {g.home_score}–{g.away_score}
                        </span>
                      ) : (
                        <span className="text-zinc-600">—</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <span
                        className={
                          homeWon ? "text-emerald-400 font-semibold" : "text-zinc-400"
                        }
                      >
                        {pct(p.home_win_prob)}
                      </span>
                    </td>
                    <td className={`px-4 py-3 text-right ${confColor}`}>
                      {confLabel}
                    </td>
                    <td className={`px-4 py-3 text-right font-mono ${brierColor(p.brier_score)}`}>
                      {p.brier_score.toFixed(4)}
                    </td>
                    <td className="px-4 py-3 text-right text-xs text-zinc-600">
                      {p.model_version}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
