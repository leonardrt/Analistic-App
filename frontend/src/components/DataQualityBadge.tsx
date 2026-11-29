import type { DataQuality } from "@/types";
import clsx from "clsx";

const CONFIG: Record<DataQuality, { label: string; classes: string }> = {
  ok:           { label: "Datos completos",   classes: "bg-emerald-900/50 text-emerald-400 border border-emerald-700" },
  degraded:     { label: "Datos limitados",   classes: "bg-yellow-900/50 text-yellow-400 border border-yellow-700" },
  insufficient: { label: "Datos insuficientes", classes: "bg-red-900/50 text-red-400 border border-red-700" },
};

export function DataQualityBadge({ quality }: { quality: DataQuality }) {
  const { label, classes } = CONFIG[quality] ?? CONFIG.insufficient;
  return (
    <span className={clsx("inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium", classes)}>
      <span className="size-1.5 rounded-full bg-current opacity-80" />
      {label}
    </span>
  );
}
