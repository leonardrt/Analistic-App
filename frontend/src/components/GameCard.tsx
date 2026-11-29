import Link from "next/link";
import type { Game } from "@/types";
import { DataQualityBadge } from "./DataQualityBadge";

interface Props {
  game: Game;
}

const STATUS_LABEL: Record<string, string> = {
  scheduled: "Programado",
  in_progress: "En curso",
  final: "Finalizado",
  postponed: "Pospuesto",
};

export function GameCard({ game }: Props) {
  const time = new Date(game.scheduled_at).toLocaleTimeString("es-DO", {
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "America/Santo_Domingo",
  });

  return (
    <Link href={`/games/${game.id}`}>
      <article className="group relative flex flex-col gap-4 rounded-2xl border border-zinc-700 bg-zinc-800/60 p-5 transition hover:border-indigo-500/60 hover:bg-zinc-800">
        {/* Demo badge */}
        {game.is_demo && (
          <span className="absolute right-3 top-3 rounded-full bg-amber-500/20 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-amber-400">
            Demo
          </span>
        )}

        {/* Teams + scores */}
        <div className="flex items-center justify-between gap-4">
          <div className="flex flex-col items-center gap-1">
            <span className="text-2xl font-black text-white">
              {game.home_team.abbreviation}
            </span>
            <span className="text-xs text-zinc-400">{game.home_team.city}</span>
          </div>

          <div className="flex flex-col items-center">
            {game.status === "final" ? (
              <span className="text-3xl font-black text-white">
                {game.home_score} — {game.away_score}
              </span>
            ) : (
              <span className="text-sm font-medium text-zinc-300">{time}</span>
            )}
            <span className="mt-1 text-xs text-zinc-500">
              {STATUS_LABEL[game.status] ?? game.status}
            </span>
          </div>

          <div className="flex flex-col items-center gap-1">
            <span className="text-2xl font-black text-white">
              {game.away_team.abbreviation}
            </span>
            <span className="text-xs text-zinc-400">{game.away_team.city}</span>
          </div>
        </div>

        {/* Footer */}
        <div className="flex items-center justify-between">
          <span className="text-xs text-zinc-500">
            {game.season_type === "playoffs" ? "Playoffs" : "Temporada regular"} · {game.season}/{game.season + 1}
          </span>
          <span className="text-xs font-medium text-indigo-400 opacity-0 transition group-hover:opacity-100">
            Ver análisis →
          </span>
        </div>
      </article>
    </Link>
  );
}
