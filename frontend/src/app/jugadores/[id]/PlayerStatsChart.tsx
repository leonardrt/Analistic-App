"use client";

import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from "recharts";
import type { PlayerSeasonStats } from "@/types";

interface Props {
  stats: PlayerSeasonStats[];
}

export default function PlayerStatsChart({ stats }: Props) {
  // Keep only regular season, deduplicate by season (sum if multi-team, using first entry)
  const regularSeasons = stats
    .filter((s) => s.season_type === "regular")
    .sort((a, b) => a.season - b.season);

  // If a player had two teams in the same season, prefer the one with more GP
  const bySeasonMap = new Map<number, PlayerSeasonStats>();
  for (const s of regularSeasons) {
    const existing = bySeasonMap.get(s.season);
    if (!existing || (s.games_played ?? 0) > (existing.games_played ?? 0)) {
      bySeasonMap.set(s.season, s);
    }
  }

  const data = Array.from(bySeasonMap.values()).map((s) => ({
    season: `${s.season}-${String(s.season + 1).slice(2)}`,
    PTS: s.pts_per_game,
    AST: s.ast_per_game,
    REB: s.reb_per_game,
  }));

  if (data.length < 2) return null;

  return (
    <div className="rounded-lg border border-zinc-800 bg-zinc-900 p-4">
      <ResponsiveContainer width="100%" height={260}>
        <LineChart data={data} margin={{ top: 5, right: 20, left: 0, bottom: 5 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#27272a" />
          <XAxis
            dataKey="season"
            tick={{ fill: "#71717a", fontSize: 11 }}
            tickLine={false}
          />
          <YAxis
            tick={{ fill: "#71717a", fontSize: 11 }}
            tickLine={false}
            axisLine={false}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: "#18181b",
              border: "1px solid #3f3f46",
              borderRadius: 6,
              color: "#e4e4e7",
              fontSize: 12,
            }}
          />
          <Legend
            wrapperStyle={{ fontSize: 12, color: "#a1a1aa" }}
          />
          <Line
            type="monotone"
            dataKey="PTS"
            stroke="#818cf8"
            strokeWidth={2}
            dot={{ r: 3, fill: "#818cf8" }}
            activeDot={{ r: 5 }}
          />
          <Line
            type="monotone"
            dataKey="AST"
            stroke="#34d399"
            strokeWidth={2}
            dot={{ r: 3, fill: "#34d399" }}
            activeDot={{ r: 5 }}
          />
          <Line
            type="monotone"
            dataKey="REB"
            stroke="#fb923c"
            strokeWidth={2}
            dot={{ r: 3, fill: "#fb923c" }}
            activeDot={{ r: 5 }}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
