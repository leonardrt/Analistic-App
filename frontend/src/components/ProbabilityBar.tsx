"use client";

interface Props {
  homeTeam: string;
  awayTeam: string;
  homeProb: number | null;
  awayProb: number | null;
  confidence: string | null;
  dataQuality: string;
}

export function ProbabilityBar({
  homeTeam,
  awayTeam,
  homeProb,
  awayProb,
  confidence,
  dataQuality,
}: Props) {
  if (dataQuality === "insufficient" || homeProb === null || awayProb === null) {
    return (
      <div className="rounded-xl border border-zinc-700 bg-zinc-800/50 p-4 text-center">
        <p className="text-sm text-zinc-400">
          No se emite conclusión — datos insuficientes para este partido.
        </p>
      </div>
    );
  }

  const homePct = Math.round(homeProb * 100);
  const awayPct = Math.round(awayProb * 100);

  return (
    <div className="space-y-3">
      {/* Barra principal */}
      <div className="flex h-10 w-full overflow-hidden rounded-xl">
        <div
          className="flex items-center justify-end pr-3 text-sm font-bold text-white transition-all"
          style={{ width: `${homePct}%`, background: "linear-gradient(90deg,#4f46e5,#6366f1)" }}
        >
          {homePct}%
        </div>
        <div
          className="flex items-center pl-3 text-sm font-bold text-white transition-all"
          style={{ width: `${awayPct}%`, background: "linear-gradient(90deg,#0ea5e9,#38bdf8)" }}
        >
          {awayPct}%
        </div>
      </div>

      {/* Etiquetas */}
      <div className="flex justify-between text-xs text-zinc-400">
        <span>{homeTeam} (local)</span>
        <span>{awayTeam} (visitante)</span>
      </div>

      {/* Confianza */}
      {confidence && (
        <p className="text-center text-xs text-zinc-500">
          Confianza:{" "}
          <span
            className={
              confidence === "high"
                ? "text-emerald-400"
                : confidence === "medium"
                ? "text-yellow-400"
                : "text-zinc-400"
            }
          >
            {confidence === "high" ? "Alta" : confidence === "medium" ? "Media" : "Baja"}
          </span>
          {" · "}
          <span className="italic">
            Estimación estadística — no garantiza resultado.
          </span>
        </p>
      )}
    </div>
  );
}
