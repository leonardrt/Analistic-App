import { getAccuracy } from "@/lib/api";
import type { AccuracyStats, CalibrationBucket, ConfidenceBand } from "@/types";

export const revalidate = 3600; // revalidar cada hora

export default async function ValidacionPage() {
  let stats: AccuracyStats | null = null;
  let error: string | null = null;

  try {
    stats = await getAccuracy();
  } catch {
    error = "No se pudo conectar con el servidor de análisis.";
  }

  return (
    <div className="space-y-10">
      {/* Header */}
      <div>
        <h1 className="text-3xl font-black text-white">Validación del Modelo</h1>
        <p className="mt-1 text-sm text-zinc-400">
          Precisión histórica sobre partidos finalizados con pronóstico registrado.
        </p>
      </div>

      {error && (
        <div className="rounded-xl border border-red-800 bg-red-950/40 p-4 text-sm text-red-400">
          {error}
        </div>
      )}

      {stats && (
        <>
          {/* Demo notice */}
          {stats.is_demo && (
            <div className="rounded-lg border border-amber-700 bg-amber-900/20 p-3 text-xs text-amber-400">
              Modo demo — las estadísticas reflejan datos de fixture, no partidos reales.
            </div>
          )}

          {/* Sin datos aún */}
          {stats.total_resolved === 0 && (
            <div className="rounded-xl border border-zinc-700 bg-zinc-800/40 p-8 text-center">
              <p className="text-zinc-400">Sin partidos resueltos aún.</p>
              <p className="mt-1 text-xs text-zinc-600">
                Las métricas aparecerán cuando haya partidos finalizados con pronóstico.
              </p>
            </div>
          )}

          {/* Métricas globales */}
          {stats.total_resolved > 0 && (
            <>
              <section>
                <h2 className="mb-4 text-lg font-bold text-white">Métricas generales</h2>
                <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
                  <MetricCard
                    label="Partidos evaluados"
                    value={stats.total_resolved.toString()}
                  />
                  <MetricCard
                    label="Predicciones correctas"
                    value={stats.correct_predictions.toString()}
                  />
                  <MetricCard
                    label="Accuracy"
                    value={stats.accuracy !== null ? pct(stats.accuracy) : "—"}
                    highlight={
                      stats.accuracy !== null
                        ? stats.accuracy >= 0.6
                          ? "green"
                          : stats.accuracy >= 0.5
                          ? "yellow"
                          : "red"
                        : undefined
                    }
                  />
                  <MetricCard
                    label="Brier Score"
                    value={stats.mean_brier !== null ? stats.mean_brier.toFixed(4) : "—"}
                    sub={`ref. coin-flip: ${stats.brier_reference.coin_flip}`}
                    highlight={
                      stats.mean_brier !== null
                        ? stats.mean_brier < 0.20
                          ? "green"
                          : stats.mean_brier < 0.24
                          ? "yellow"
                          : "red"
                        : undefined
                    }
                  />
                </div>
                <p className="mt-2 text-xs text-zinc-600">
                  Brier score: 0 = perfecto · {stats.brier_reference.coin_flip} = tirada de moneda · 1 = peor posible.
                </p>
              </section>

              {/* Por nivel de confianza */}
              <section>
                <h2 className="mb-4 text-lg font-bold text-white">Por nivel de confianza</h2>
                <ConfidenceTable bands={stats.by_confidence} />
              </section>

              {/* Calibración */}
              {stats.calibration.length > 0 && (
                <section>
                  <h2 className="mb-1 text-lg font-bold text-white">Calibración</h2>
                  <p className="mb-4 text-xs text-zinc-500">
                    Un modelo bien calibrado tiene la tasa de victorias real cerca de la probabilidad predicha.
                  </p>
                  <CalibrationTable buckets={stats.calibration} />
                </section>
              )}
            </>
          )}

          <p className="text-xs text-zinc-600">
            Generado: {new Date(stats.generated_at).toLocaleString("es-DO")}
          </p>
        </>
      )}
    </div>
  );
}

// ─────────────────────────────────────────────────────────────────────────────
// Subcomponentes
// ─────────────────────────────────────────────────────────────────────────────

type Highlight = "green" | "yellow" | "red";

function MetricCard({
  label,
  value,
  sub,
  highlight,
}: {
  label: string;
  value: string;
  sub?: string;
  highlight?: Highlight;
}) {
  const color =
    highlight === "green"
      ? "text-emerald-400"
      : highlight === "yellow"
      ? "text-amber-400"
      : highlight === "red"
      ? "text-red-400"
      : "text-white";

  return (
    <div className="rounded-xl border border-zinc-700 bg-zinc-800/60 p-4">
      <p className="text-xs text-zinc-500">{label}</p>
      <p className={`mt-1 text-2xl font-black ${color}`}>{value}</p>
      {sub && <p className="mt-0.5 text-xs text-zinc-600">{sub}</p>}
    </div>
  );
}

function ConfidenceTable({
  bands,
}: {
  bands: Record<string, ConfidenceBand>;
}) {
  const order = ["high", "medium", "low"] as const;
  const labels: Record<string, string> = {
    high: "Alta",
    medium: "Media",
    low: "Baja",
  };

  return (
    <div className="overflow-hidden rounded-xl border border-zinc-700">
      <table className="w-full text-sm">
        <thead className="bg-zinc-800/80">
          <tr>
            <th className="px-4 py-3 text-left text-xs font-semibold text-zinc-400">Confianza</th>
            <th className="px-4 py-3 text-right text-xs font-semibold text-zinc-400">Partidos</th>
            <th className="px-4 py-3 text-right text-xs font-semibold text-zinc-400">Correctas</th>
            <th className="px-4 py-3 text-right text-xs font-semibold text-zinc-400">Accuracy</th>
            <th className="px-4 py-3 text-right text-xs font-semibold text-zinc-400">Brier</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-zinc-800">
          {order.map((level) => {
            const band = bands[level];
            if (!band) return null;
            return (
              <tr key={level} className="bg-zinc-900/40">
                <td className="px-4 py-3 font-medium text-white">{labels[level]}</td>
                <td className="px-4 py-3 text-right text-zinc-300">{band.total}</td>
                <td className="px-4 py-3 text-right text-zinc-300">{band.correct}</td>
                <td className="px-4 py-3 text-right">
                  {band.accuracy !== null ? (
                    <span
                      className={
                        band.accuracy >= 0.65
                          ? "text-emerald-400"
                          : band.accuracy >= 0.5
                          ? "text-amber-400"
                          : "text-red-400"
                      }
                    >
                      {pct(band.accuracy)}
                    </span>
                  ) : (
                    <span className="text-zinc-600">—</span>
                  )}
                </td>
                <td className="px-4 py-3 text-right text-zinc-300">
                  {band.mean_brier !== null ? band.mean_brier.toFixed(4) : "—"}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function CalibrationTable({ buckets }: { buckets: CalibrationBucket[] }) {
  return (
    <div className="overflow-hidden rounded-xl border border-zinc-700">
      <table className="w-full text-sm">
        <thead className="bg-zinc-800/80">
          <tr>
            <th className="px-4 py-3 text-left text-xs font-semibold text-zinc-400">
              Prob. predicha
            </th>
            <th className="px-4 py-3 text-right text-xs font-semibold text-zinc-400">
              Prob. media
            </th>
            <th className="px-4 py-3 text-right text-xs font-semibold text-zinc-400">
              Tasa real de victoria
            </th>
            <th className="px-4 py-3 text-right text-xs font-semibold text-zinc-400">N</th>
            <th className="px-4 py-3 text-right text-xs font-semibold text-zinc-400">
              Error calibración
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-zinc-800">
          {buckets.map((b) => {
            const error = Math.abs(b.predicted_avg - b.actual_win_rate);
            return (
              <tr key={b.bucket} className="bg-zinc-900/40">
                <td className="px-4 py-3 font-mono text-zinc-300">{b.bucket}</td>
                <td className="px-4 py-3 text-right text-zinc-300">{pct(b.predicted_avg)}</td>
                <td className="px-4 py-3 text-right">
                  <span
                    className={
                      error < 0.05
                        ? "text-emerald-400"
                        : error < 0.10
                        ? "text-amber-400"
                        : "text-red-400"
                    }
                  >
                    {pct(b.actual_win_rate)}
                  </span>
                </td>
                <td className="px-4 py-3 text-right text-zinc-500">{b.n}</td>
                <td className="px-4 py-3 text-right text-zinc-500">±{pct(error)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function pct(n: number): string {
  return (n * 100).toFixed(1) + "%";
}
