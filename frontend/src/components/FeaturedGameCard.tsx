import Link from "next/link";
import type { Game, Prediction } from "@/types";

interface Props {
  game: Game;
  prediction: Prediction | null;
}

const STATUS_LABEL: Record<string, string> = {
  scheduled: "Programado",
  in_progress: "En curso",
  final: "Finalizado",
  postponed: "Pospuesto",
};

function ProbBar({ homeProb, awayProb }: { homeProb: number; awayProb: number }) {
  const h = Math.round(homeProb * 100);
  const a = Math.round(awayProb * 100);
  return (
    <div className="space-y-1.5">
      <div className="flex overflow-hidden rounded-full bg-zinc-800 h-2.5">
        <div
          className="bg-indigo-500 transition-all"
          style={{ width: `${h}%` }}
        />
        <div
          className="bg-zinc-600 transition-all"
          style={{ width: `${a}%` }}
        />
      </div>
      <div className="flex justify-between text-xs text-zinc-400">
        <span className="font-semibold text-indigo-400">{h}%</span>
        <span className="text-zinc-500">prob. victoria</span>
        <span className="font-semibold text-zinc-300">{a}%</span>
      </div>
    </div>
  );
}

export function FeaturedGameCard({ game, prediction }: Props) {
  const time = new Date(game.scheduled_at).toLocaleTimeString("es-DO", {
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "America/Santo_Domingo",
  });

  const factors = prediction?.key_factors;

  return (
    <Link href={`/games/${game.id}`}>
      <article className="group rounded-2xl border border-indigo-800/40 bg-gradient-to-br from-indigo-950/40 to-zinc-900 p-6 transition hover:border-indigo-600/60">
        {/* Header */}
        <div className="mb-5 flex items-center justify-between">
          <span className="text-xs font-semibold uppercase tracking-wider text-indigo-400">
            Partido destacado
          </span>
          <div className="flex items-center gap-2">
            {game.is_demo && (
              <span className="rounded-full bg-amber-500/20 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-amber-400">
                Demo
              </span>
            )}
            <span className="text-xs text-zinc-500">
              {game.status === "final"
                ? "Finalizado"
                : STATUS_LABEL[game.status] ?? game.status}
            </span>
          </div>
        </div>

        {/* Teams */}
        <div className="mb-6 flex items-center justify-between gap-4">
          <div className="flex flex-col items-start gap-1">
            <span className="text-3xl font-black text-white">
              {game.home_team.abbreviation}
            </span>
            <span className="text-sm text-zinc-400">{game.home_team.full_name}</span>
          </div>

          <div className="flex flex-col items-center">
            {game.status === "final" ? (
              <span className="text-4xl font-black text-white">
                {game.home_score}
                <span className="mx-2 text-zinc-500">—</span>
                {game.away_score}
              </span>
            ) : (
              <>
                <span className="text-2xl font-black text-zinc-500">VS</span>
                <span className="mt-1 text-sm text-zinc-400">{time}</span>
              </>
            )}
          </div>

          <div className="flex flex-col items-end gap-1">
            <span className="text-3xl font-black text-white">
              {game.away_team.abbreviation}
            </span>
            <span className="text-sm text-zinc-400">{game.away_team.full_name}</span>
          </div>
        </div>

        {/* Probability bar */}
        {prediction?.home_win_prob != null && prediction?.away_win_prob != null && (
          <div className="mb-5">
            <ProbBar
              homeProb={prediction.home_win_prob}
              awayProb={prediction.away_win_prob}
            />
          </div>
        )}

        {/* Key factors */}
        {factors && (
          <div className="mt-4 flex flex-wrap gap-3 border-t border-zinc-800 pt-4">
            {factors.elo_diff != null && (
              <span className="rounded-lg bg-zinc-800/60 px-3 py-1 text-xs text-zinc-300">
                ELO diff:{" "}
                <span className="font-semibold text-white">
                  {Number(factors.elo_diff) > 0 ? "+" : ""}
                  {Number(factors.elo_diff).toFixed(0)}
                </span>
              </span>
            )}
            {factors.home_rest_days != null && (
              <span className="rounded-lg bg-zinc-800/60 px-3 py-1 text-xs text-zinc-300">
                Descanso local:{" "}
                <span className="font-semibold text-white">
                  {String(factors.home_rest_days)}d
                </span>
              </span>
            )}
            {factors.away_rest_days != null && (
              <span className="rounded-lg bg-zinc-800/60 px-3 py-1 text-xs text-zinc-300">
                Descanso visitante:{" "}
                <span className="font-semibold text-white">
                  {String(factors.away_rest_days)}d
                </span>
              </span>
            )}
            {prediction?.confidence && (
              <span
                className={`rounded-lg px-3 py-1 text-xs font-semibold ${
                  prediction.confidence === "high"
                    ? "bg-emerald-900/40 text-emerald-400"
                    : prediction.confidence === "medium"
                    ? "bg-amber-900/40 text-amber-400"
                    : "bg-zinc-800/60 text-zinc-400"
                }`}
              >
                Confianza {prediction.confidence === "high"
                  ? "Alta"
                  : prediction.confidence === "medium"
                  ? "Media"
                  : "Baja"}
              </span>
            )}
          </div>
        )}

        {!prediction && (
          <p className="mt-4 text-xs text-zinc-600">
            Sin predicción disponible — ver análisis completo →
          </p>
        )}
      </article>
    </Link>
  );
}
