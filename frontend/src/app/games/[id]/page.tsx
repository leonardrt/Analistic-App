import { getGame, getPrediction } from "@/lib/api";
import { ProbabilityBar } from "@/components/ProbabilityBar";
import { DataQualityBadge } from "@/components/DataQualityBadge";
import type { Game, Prediction } from "@/types";

interface Props {
   params: Promise<{ id: string }>;
}

export default async function GameDetailPage({ params }: Props) {
  const { id } = await params;
  const gameId = Number(id);

  let game: Game | null = null;
  let prediction: Prediction | null = null;

  try { game = await getGame(gameId); } catch {}
  try { prediction = await getPrediction(gameId); } catch {}

  if (!game) {
    return (
      <div className="rounded-xl border border-red-800 bg-red-950/40 p-6 text-red-400">
        Partido no encontrado.
      </div>
    );
  }

  const time = new Date(game.scheduled_at).toLocaleTimeString("es-DO", {
    hour: "2-digit", minute: "2-digit", timeZone: "America/Santo_Domingo",
  });

  return (
    <div className="space-y-8">
      {/* Demo notice */}
      {game.is_demo && (
        <div className="rounded-lg border border-amber-700 bg-amber-900/20 p-3 text-xs text-amber-400">
          Datos de demostración — no corresponden a un partido real.
        </div>
      )}

      {/* Match header */}
      <div className="rounded-2xl border border-zinc-700 bg-zinc-800/60 p-6">
        <div className="flex items-center justify-around gap-4">
          <div className="flex flex-col items-center gap-1">
            <span className="text-5xl font-black text-white">{game.home_team.abbreviation}</span>
            <span className="text-sm text-zinc-400">{game.home_team.full_name}</span>
            <span className="text-xs text-zinc-500">Local</span>
          </div>
          <div className="flex flex-col items-center gap-1 text-zinc-400">
            {game.status === "final" ? (
              <span className="text-4xl font-black text-white">
                {game.home_score} — {game.away_score}
              </span>
            ) : (
              <span className="text-2xl font-semibold text-zinc-300">{time}</span>
            )}
            <span className="text-xs capitalize">
              {game.season_type === "playoffs" ? "Playoffs" : "Temporada regular"}
            </span>
          </div>
          <div className="flex flex-col items-center gap-1">
            <span className="text-5xl font-black text-white">{game.away_team.abbreviation}</span>
            <span className="text-sm text-zinc-400">{game.away_team.full_name}</span>
            <span className="text-xs text-zinc-500">Visitante</span>
          </div>
        </div>
      </div>

      {/* Prediction section */}
      <section className="space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-bold text-white">Análisis de probabilidades</h2>
          {prediction && <DataQualityBadge quality={prediction.data_quality as any} />}
        </div>

        {!prediction && (
          <div className="rounded-xl border border-zinc-700 bg-zinc-800/40 p-6 text-center text-zinc-400 text-sm">
            No se pudo calcular el pronóstico para este partido.
          </div>
        )}

        {prediction && (
          <div className="rounded-2xl border border-zinc-700 bg-zinc-800/60 p-6 space-y-6">
            <ProbabilityBar
              homeTeam={game.home_team.abbreviation}
              awayTeam={game.away_team.abbreviation}
              homeProb={prediction.home_win_prob}
              awayProb={prediction.away_win_prob}
              confidence={prediction.confidence}
              dataQuality={prediction.data_quality}
            />

            {/* Key factors */}
            {prediction.key_factors && (
              <div>
                <h3 className="mb-3 text-sm font-semibold text-zinc-300">Factores clave</h3>
                <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
                  {Object.entries(prediction.key_factors).map(([k, v]) => (
                    <div key={k} className="rounded-lg bg-zinc-900 px-3 py-2">
                      <p className="text-xs text-zinc-500 capitalize">{k.replace(/_/g, " ")}</p>
                      <p className="text-sm font-semibold text-white">
                        {v !== null ? v.toString() : "—"}
                      </p>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Value indicators */}
            {prediction.value_indicators.length > 0 && (
              <div>
                <h3 className="mb-3 text-sm font-semibold text-zinc-300">
                  Comparación con cuotas de mercado
                </h3>
                <p className="mb-3 text-xs text-zinc-600 italic">
                  Un EV positivo es una estimación sujeta a error, no una garantía de beneficio.
                </p>
                <div className="space-y-2">
                  {prediction.value_indicators.map((vi) => (
                    <div key={vi.bookmaker} className="flex items-center justify-between rounded-lg bg-zinc-900 px-4 py-3 text-sm">
                      <span className="text-zinc-300 font-medium">{vi.bookmaker}</span>
                      <div className="flex gap-6 text-xs">
                        <span>
                          Local EV:{" "}
                          <span className={vi.home_ev !== null && vi.home_ev > 0 ? "text-emerald-400" : "text-zinc-400"}>
                            {vi.home_ev !== null ? (vi.home_ev * 100).toFixed(1) + "%" : "—"}
                          </span>
                        </span>
                        <span>
                          Visitante EV:{" "}
                          <span className={vi.away_ev !== null && vi.away_ev > 0 ? "text-emerald-400" : "text-zinc-400"}>
                            {vi.away_ev !== null ? (vi.away_ev * 100).toFixed(1) + "%" : "—"}
                          </span>
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Metadata */}
            <p className="text-xs text-zinc-600">
              Modelo: <code>{prediction.model_version}</code> ·
              Emitido: {new Date(prediction.issued_at).toLocaleString("es-DO")}
              {prediction.brier_score !== null && ` · Brier: ${prediction.brier_score.toFixed(4)}`}
            </p>
          </div>
        )}
      </section>
    </div>
  );
}
