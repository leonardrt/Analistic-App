import { notFound } from "next/navigation";
import Link from "next/link";
import { getPlayer } from "@/lib/api";
import type { PlayerSeasonStats, PlayerTeamHistory } from "@/types";
import PlayerStatsChart from "./PlayerStatsChart";

function fmtPct(v: number | null): string {
  if (v == null) return "—";
  return `${(v * 100).toFixed(1)}%`;
}

function fmtStat(v: number | null, decimals = 1): string {
  if (v == null) return "—";
  return v.toFixed(decimals);
}

function heightDisplay(inches: number | null): string {
  if (!inches) return "—";
  const ft = Math.floor(inches / 12);
  const inch = Math.round(inches % 12);
  return `${ft}'${inch}" (${inches} in)`;
}

const AVAIL_COLOR: Record<string, string> = {
  available: "text-green-400",
  questionable: "text-yellow-400",
  doubtful: "text-orange-400",
  out: "text-red-400",
  unknown: "text-zinc-500",
};

export default async function PlayerProfilePage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const playerId = parseInt(id, 10);
  if (isNaN(playerId)) notFound();

  let player;
  try {
    player = await getPlayer(playerId);
  } catch {
    notFound();
  }

  const avStatus = player.availability?.status ?? "unknown";
  const currentStats = player.season_stats.find(
    (s) => s.season === 2026 && s.season_type === "regular"
  );

  return (
    <div className="max-w-5xl mx-auto space-y-8">
      {/* Back link */}
      <Link href="/jugadores" className="text-sm text-zinc-500 hover:text-indigo-400">
        ← Volver a Jugadores
      </Link>

      {/* Header */}
      <div className="flex flex-wrap items-start gap-6">
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-3 flex-wrap">
            <h1 className="text-3xl font-bold text-zinc-100">
              {player.first_name} {player.last_name}
            </h1>
            {player.jersey_number && (
              <span className="text-2xl text-zinc-400">#{player.jersey_number}</span>
            )}
            {!player.id_verified && (
              <span
                className="rounded bg-yellow-900/60 px-2 py-0.5 text-xs text-yellow-400"
                title="ID no verificado entre fuentes BDL y nba_api"
              >
                ID no verificado
              </span>
            )}
          </div>
          <div className="mt-2 flex flex-wrap gap-4 text-sm text-zinc-400">
            {player.position && <span>Pos: {player.position}</span>}
            {player.current_team_abbr && <span>Equipo: {player.current_team_abbr}</span>}
            {player.country && <span>País: {player.country}</span>}
            {player.college && <span>Universidad: {player.college}</span>}
            {player.height_inches && (
              <span>Altura: {heightDisplay(player.height_inches)}</span>
            )}
            {player.weight_pounds && (
              <span>Peso: {player.weight_pounds} lbs</span>
            )}
          </div>
          {player.draft_year && (
            <p className="mt-1 text-sm text-zinc-500">
              Draft {player.draft_year} · Ronda {player.draft_round} · Pick {player.draft_pick}
            </p>
          )}
        </div>

        {/* Availability badge */}
        <div className="rounded-lg border border-zinc-800 bg-zinc-900 px-5 py-4 text-center min-w-[140px]">
          <p className="text-xs text-zinc-500 mb-1">Disponibilidad</p>
          <p className={`text-lg font-semibold capitalize ${AVAIL_COLOR[avStatus]}`}>
            {avStatus}
          </p>
          {player.availability?.injury_description && (
            <p className="mt-1 text-xs text-zinc-500 max-w-[180px]">
              {player.availability.injury_description}
            </p>
          )}
          {!player.availability && (
            <p className="text-xs text-zinc-600 mt-1">Sin reporte disponible</p>
          )}
        </div>
      </div>

      {/* Current season stats */}
      {currentStats && (
        <section>
          <h2 className="text-lg font-semibold text-zinc-200 mb-3">
            Temporada 2026-27
          </h2>
          <div className="grid grid-cols-4 sm:grid-cols-7 gap-3">
            {(
              [
                ["GP", currentStats.games_played, 0],
                ["PTS", currentStats.pts_per_game, 1],
                ["AST", currentStats.ast_per_game, 1],
                ["REB", currentStats.reb_per_game, 1],
                ["STL", currentStats.stl_per_game, 1],
                ["BLK", currentStats.blk_per_game, 1],
                ["TOV", currentStats.tov_per_game, 1],
              ] as [string, number | null, number][]
            ).map(([label, val, dec]) => (
              <div
                key={label}
                className="rounded-lg bg-zinc-900 border border-zinc-800 px-3 py-3 text-center"
              >
                <p className="text-xs text-zinc-500">{label}</p>
                <p className="mt-1 text-xl font-bold text-zinc-100">
                  {fmtStat(val, dec)}
                </p>
              </div>
            ))}
          </div>
          <div className="mt-3 flex gap-6 text-sm text-zinc-400">
            <span>FG%: {fmtPct(currentStats.fg_pct)}</span>
            <span>3P%: {fmtPct(currentStats.fg3_pct)}</span>
            <span>FT%: {fmtPct(currentStats.ft_pct)}</span>
            <span>MIN: {fmtStat(currentStats.min_per_game)}</span>
          </div>
        </section>
      )}

      {/* Stats chart */}
      {player.season_stats.length > 1 && (
        <section>
          <h2 className="text-lg font-semibold text-zinc-200 mb-3">
            Evolución de estadísticas
          </h2>
          <PlayerStatsChart stats={player.season_stats} />
        </section>
      )}

      {/* Career stats table */}
      {player.season_stats.length > 0 && (
        <section>
          <h2 className="text-lg font-semibold text-zinc-200 mb-3">
            Stats por temporada
          </h2>
          <div className="overflow-x-auto rounded-lg border border-zinc-800">
            <table className="w-full text-sm">
              <thead className="bg-zinc-900 text-zinc-400 text-xs uppercase">
                <tr>
                  <th className="px-3 py-2 text-left">Temporada</th>
                  <th className="px-3 py-2 text-left">Equipo</th>
                  <th className="px-3 py-2 text-right">GP</th>
                  <th className="px-3 py-2 text-right">PTS</th>
                  <th className="px-3 py-2 text-right">AST</th>
                  <th className="px-3 py-2 text-right">REB</th>
                  <th className="px-3 py-2 text-right">STL</th>
                  <th className="px-3 py-2 text-right">BLK</th>
                  <th className="px-3 py-2 text-right">FG%</th>
                  <th className="px-3 py-2 text-right">3P%</th>
                  <th className="px-3 py-2 text-right">FT%</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-800">
                {player.season_stats.map((s: PlayerSeasonStats) => (
                  <tr
                    key={`${s.season}-${s.team_id}-${s.season_type}`}
                    className={
                      s.season === 2026 && s.season_type === "regular"
                        ? "bg-indigo-900/20"
                        : "hover:bg-zinc-800/30"
                    }
                  >
                    <td className="px-3 py-2 text-zinc-300">
                      {s.season}-{String(s.season + 1).slice(2)}
                    </td>
                    <td className="px-3 py-2 text-zinc-300">{s.team_abbr ?? "—"}</td>
                    <td className="px-3 py-2 text-right text-zinc-300">{s.games_played ?? "—"}</td>
                    <td className="px-3 py-2 text-right text-zinc-200 font-medium">
                      {fmtStat(s.pts_per_game)}
                    </td>
                    <td className="px-3 py-2 text-right text-zinc-300">{fmtStat(s.ast_per_game)}</td>
                    <td className="px-3 py-2 text-right text-zinc-300">{fmtStat(s.reb_per_game)}</td>
                    <td className="px-3 py-2 text-right text-zinc-300">{fmtStat(s.stl_per_game)}</td>
                    <td className="px-3 py-2 text-right text-zinc-300">{fmtStat(s.blk_per_game)}</td>
                    <td className="px-3 py-2 text-right text-zinc-300">{fmtPct(s.fg_pct)}</td>
                    <td className="px-3 py-2 text-right text-zinc-300">{fmtPct(s.fg3_pct)}</td>
                    <td className="px-3 py-2 text-right text-zinc-300">{fmtPct(s.ft_pct)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="mt-2 text-xs text-zinc-600">
            Fuente: nba_api (stats.nba.com). Fila resaltada = temporada activa 2026-27.
          </p>
        </section>
      )}

      {/* Team history timeline */}
      {player.team_history.length > 0 && (
        <section>
          <h2 className="text-lg font-semibold text-zinc-200 mb-3">
            Historial de equipos
          </h2>
          <div className="space-y-2">
            {player.team_history.map((h: PlayerTeamHistory, i: number) => (
              <div
                key={i}
                className="flex items-center gap-4 rounded-lg border border-zinc-800 bg-zinc-900/50 px-4 py-3"
              >
                <div className="text-sm font-medium text-zinc-200 w-20">
                  {h.season}-{String(h.season + 1).slice(2)}
                </div>
                <div className="font-semibold text-zinc-100 w-16">
                  {h.team_abbr ?? "—"}
                </div>
                <div className="text-sm text-zinc-500 flex-1">{h.team_full_name}</div>
                <div className="flex gap-2 text-xs">
                  <span className="rounded bg-zinc-800 px-2 py-0.5 text-zinc-400">
                    {h.source}
                  </span>
                  {h.confirmed && (
                    <span className="rounded bg-green-900/50 px-2 py-0.5 text-green-400">
                      confirmado
                    </span>
                  )}
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Coverage note */}
      <p className="text-xs text-zinc-600 border-t border-zinc-800 pt-4">
        {player.coverage_note}
        {!player.id_verified && (
          <> El cruce entre BDL y nba_api no ha sido verificado para este jugador.</>
        )}
      </p>
    </div>
  );
}
