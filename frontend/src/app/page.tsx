import { getTodayGames, getPrediction, getAccuracy, getRecentPredictions } from "@/lib/api";
import type { Game, Prediction, Sport } from "@/types";
import { StatsCard } from "@/components/StatsCard";
import { FeaturedGameCard } from "@/components/FeaturedGameCard";
import { UpcomingGamesPanel } from "@/components/UpcomingGamesPanel";
import { AlertsPanel } from "@/components/AlertsPanel";
import { CalibrationChart } from "@/components/CalibrationChart";
import { HistoricalTable } from "@/components/HistoricalTable";

export const revalidate = 300;

interface PageProps {
  searchParams: Promise<{ sport?: string }>;
}

export default async function HomePage({ searchParams }: PageProps) {
  const { sport: rawSport = "nba" } = await searchParams;
  const sport = rawSport as Sport;

  // Parallel fetches — each with its own fallback
  const [games, accuracy, recent] = await Promise.all([
    getTodayGames(undefined, sport).catch((): Game[] => []),
    getAccuracy().catch(() => null),
    getRecentPredictions(10, sport).catch(() => []),
  ]);

  // Featured game: first scheduled or in_progress; fall back to first game
  const featured =
    games.find((g) => g.status === "scheduled" || g.status === "in_progress") ??
    games[0] ??
    null;

  // Upcoming: all games except featured, capped at 4
  const upcoming = games.filter((g) => g.id !== featured?.id).slice(0, 4);

  // Fetch featured prediction + upcoming predictions in parallel
  const featuredPred: Prediction | null = featured
    ? await getPrediction(featured.id).catch(() => null)
    : null;

  const upcomingPredResults = await Promise.allSettled(
    upcoming.map((g) => getPrediction(g.id))
  );
  const predByGame: Record<number, Prediction | null> = {};
  upcoming.forEach((g, i) => {
    const r = upcomingPredResults[i];
    predByGame[g.id] = r.status === "fulfilled" ? r.value : null;
  });

  // Stats cards values
  const totalResolved = accuracy?.total_resolved ?? 0;
  const accuracyPct =
    accuracy?.accuracy != null
      ? `${(accuracy.accuracy * 100).toFixed(1)}%`
      : "—";
  const brierScore =
    accuracy?.mean_brier != null ? accuracy.mean_brier.toFixed(4) : "—";
  const brierTrend =
    accuracy?.mean_brier != null
      ? accuracy.mean_brier < 0.2
        ? "up"
        : accuracy.mean_brier < 0.24
        ? "neutral"
        : "down"
      : undefined;

  const sportLabel = {
    nba: "NBA",
    mlb: "MLB",
    soccer: "Fútbol",
    nfl: "NFL",
  }[sport] ?? sport.toUpperCase();

  return (
    <div className="flex gap-6">
      {/* ── Center column ──────────────────────────────────────────── */}
      <div className="min-w-0 flex-1 space-y-6">
        {/* Stats cards */}
        <div className="grid grid-cols-3 gap-4">
          <StatsCard
            label="Partidos evaluados"
            value={String(totalResolved)}
            sub={`${sportLabel} · predicciones resueltas`}
          />
          <StatsCard
            label="Precisión general"
            value={accuracyPct}
            sub={totalResolved > 0 ? `sobre ${totalResolved} partidos` : "sin datos aún"}
            trend={
              accuracy?.accuracy != null
                ? accuracy.accuracy >= 0.6
                  ? "up"
                  : accuracy.accuracy >= 0.5
                  ? "neutral"
                  : "down"
                : undefined
            }
          />
          <StatsCard
            label="Brier Score"
            value={brierScore}
            sub={
              accuracy?.brier_reference
                ? `ref. coin-flip: ${accuracy.brier_reference.coin_flip}`
                : "0 = perfecto · 0.25 = azar"
            }
            trend={brierTrend}
          />
        </div>

        {/* Featured game hero */}
        {featured ? (
          <FeaturedGameCard game={featured} prediction={featuredPred} />
        ) : (
          <div className="rounded-2xl border border-zinc-800 bg-zinc-900/40 p-8 text-center">
            <p className="text-zinc-400">
              No hay partidos {sportLabel} programados para hoy.
            </p>
            <p className="mt-1 text-xs text-zinc-600">
              Ejecuta una sincronización manual o activa el modo demo.
            </p>
          </div>
        )}

        {/* Calibration chart */}
        {accuracy && accuracy.calibration.length > 0 && (
          <CalibrationChart
            data={accuracy.calibration}
            n={accuracy.total_resolved}
            model={recent[0]?.model_version ?? "lr_v1"}
          />
        )}

        {/* Historical predictions table */}
        <HistoricalTable predictions={recent} sport={sport} />
      </div>

      {/* ── Right panel ────────────────────────────────────────────── */}
      <div className="w-72 flex-shrink-0 space-y-6">
        <UpcomingGamesPanel games={upcoming} predictions={predByGame} />
        <AlertsPanel />
      </div>
    </div>
  );
}
