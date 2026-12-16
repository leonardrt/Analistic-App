import Link from "next/link";
import type { Game, Prediction } from "@/types";

interface Props {
  games: Game[];
  predictions: Record<number, Prediction | null>;
}

export function UpcomingGamesPanel({ games, predictions }: Props) {
  if (games.length === 0) {
    return (
      <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
        <h3 className="mb-3 text-sm font-semibold text-white">Próximos partidos</h3>
        <p className="text-xs text-zinc-500">Sin partidos próximos programados.</p>
      </div>
    );
  }

  return (
    <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
      <h3 className="mb-3 text-sm font-semibold text-white">Próximos partidos</h3>
      <div className="space-y-3">
        {games.map((game) => {
          const pred = predictions[game.id];
          const time = new Date(game.scheduled_at).toLocaleTimeString("es-DO", {
            hour: "2-digit",
            minute: "2-digit",
            timeZone: "America/Santo_Domingo",
          });
          const homeProb = pred?.home_win_prob;
          const awayProb = pred?.away_win_prob;

          return (
            <Link key={game.id} href={`/games/${game.id}`}>
              <div className="rounded-lg border border-zinc-800 bg-zinc-800/40 p-3 transition hover:border-indigo-500/40 hover:bg-zinc-800">
                {/* Teams + time */}
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2 text-sm font-semibold text-white">
                    <span>{game.home_team.abbreviation}</span>
                    <span className="text-xs text-zinc-600">vs</span>
                    <span>{game.away_team.abbreviation}</span>
                  </div>
                  <span className="text-xs text-zinc-500">{time}</span>
                </div>

                {/* Mini probability bar */}
                {homeProb != null && awayProb != null && (
                  <div className="mt-2">
                    <div className="flex overflow-hidden rounded-full bg-zinc-700 h-1.5">
                      <div
                        className="bg-indigo-500"
                        style={{ width: `${Math.round(homeProb * 100)}%` }}
                      />
                    </div>
                    <div className="mt-1 flex justify-between text-[10px] text-zinc-500">
                      <span className="text-indigo-400">
                        {Math.round(homeProb * 100)}%
                      </span>
                      <span>{Math.round(awayProb * 100)}%</span>
                    </div>
                  </div>
                )}

                {game.is_demo && (
                  <span className="mt-1 inline-block text-[10px] text-amber-500/70">
                    demo
                  </span>
                )}
              </div>
            </Link>
          );
        })}
      </div>
    </div>
  );
}
