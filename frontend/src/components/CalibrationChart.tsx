"use client";

import {
  ScatterChart,
  Scatter,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine,
  ResponsiveContainer,
} from "recharts";
import type { CalibrationBucket } from "@/types";

interface Props {
  data: CalibrationBucket[];
  n: number;
  model: string;
}

interface TooltipPayload {
  payload: { x: number; y: number; n: number };
}

function CustomTooltip({ active, payload }: { active?: boolean; payload?: TooltipPayload[] }) {
  if (!active || !payload?.length) return null;
  const d = payload[0].payload;
  return (
    <div className="rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-2 text-xs shadow-lg">
      <p className="text-zinc-300">
        Predicha: <span className="font-semibold text-white">{d.x}%</span>
      </p>
      <p className="text-zinc-300">
        Real: <span className="font-semibold text-white">{d.y}%</span>
      </p>
      <p className="text-zinc-500">N = {d.n}</p>
    </div>
  );
}

export function CalibrationChart({ data, n, model }: Props) {
  if (data.length === 0) {
    return (
      <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-5">
        <p className="text-sm font-semibold text-white">Calibración</p>
        <p className="mt-2 text-xs text-zinc-500">Sin datos de calibración disponibles.</p>
      </div>
    );
  }

  const points = data.map((b) => ({
    x: Math.round(b.predicted_avg * 100),
    y: Math.round(b.actual_win_rate * 100),
    n: b.n,
  }));

  return (
    <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-5">
      <div className="mb-4 flex items-center justify-between">
        <p className="text-sm font-semibold text-white">Calibración del Modelo</p>
        <span className="text-xs text-zinc-500">
          N={n} · {model}
        </span>
      </div>

      <ResponsiveContainer width="100%" height={200}>
        <ScatterChart margin={{ top: 4, right: 8, bottom: 4, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#27272a" />
          <XAxis
            type="number"
            dataKey="x"
            domain={[40, 100]}
            tickFormatter={(v: number) => `${v}%`}
            tick={{ fill: "#71717a", fontSize: 11 }}
            label={{ value: "Prob. predicha", position: "insideBottom", offset: -2, fill: "#52525b", fontSize: 10 }}
          />
          <YAxis
            type="number"
            dataKey="y"
            domain={[40, 100]}
            tickFormatter={(v: number) => `${v}%`}
            tick={{ fill: "#71717a", fontSize: 11 }}
            width={36}
          />
          <Tooltip content={<CustomTooltip />} />
          {/* Perfect calibration reference line y=x */}
          <ReferenceLine
            segment={[{ x: 40, y: 40 }, { x: 100, y: 100 }]}
            stroke="#4b5563"
            strokeDasharray="5 3"
            strokeWidth={1.5}
          />
          <Scatter data={points} fill="#6366f1" opacity={0.9} r={5} />
        </ScatterChart>
      </ResponsiveContainer>

      <p className="mt-2 text-xs text-zinc-600">
        Línea punteada = calibración perfecta. Puntos cerca de la línea indican buen
        ajuste entre probabilidad predicha y tasa real de victoria.
      </p>
    </div>
  );
}
