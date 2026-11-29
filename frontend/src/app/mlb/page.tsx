import { getTodayGames } from "@/lib/api";
import { GameCard } from "@/components/GameCard";
import type { Game } from "@/types";

export const revalidate = 300;

export default async function MLBPage() {
  let games: Game[] = [];
  let error: string | null = null;

  try {
    games = await getTodayGames(undefined, "mlb");
  } catch {
    error = "No se pudo conectar con el servidor de análisis.";
  }

  const today = new Date().toLocaleDateString("es-DO", {
    weekday: "long", year: "numeric", month: "long", day: "numeric",
    timeZone: "America/Santo_Domingo",
  });

  return (
    <div className="space-y-8">
      <div className="flex items-center gap-3">
        <div>
          <h1 className="text-3xl font-black text-white">MLB — Partidos de hoy</h1>
          <p className="mt-1 text-sm capitalize text-zinc-400">{today}</p>
        </div>
        <span className="rounded bg-green-700 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-white">
          MLB
        </span>
      </div>

      {error && (
        <div className="rounded-xl border border-red-800 bg-red-950/40 p-4 text-sm text-red-400">
          {error} — Verifica que el backend esté corriendo en{" "}
          <code className="rounded bg-red-900/40 px-1">localhost:8000</code>.
        </div>
      )}

      {!error && games.length === 0 && (
        <div className="rounded-xl border border-zinc-700 bg-zinc-800/40 p-8 text-center">
          <p className="text-zinc-400">No hay partidos MLB programados para hoy.</p>
          <p className="mt-1 text-xs text-zinc-600">
            Ejecuta una sincronización manual o activa el modo demo.
          </p>
        </div>
      )}

      {games.length > 0 && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {games.map((g) => (
            <GameCard key={g.id} game={g} />
          ))}
        </div>
      )}

      <p className="text-center text-xs text-zinc-600">
        Las probabilidades son estimaciones estadísticas sujetas a error.
        No constituyen consejo de apuesta ni garantía de resultado.
      </p>
    </div>
  );
}
