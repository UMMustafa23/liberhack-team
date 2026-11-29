import type { MetricComparison } from "@/lib/endpoints/analytics";
import { formatSigned, toNumber } from "@/lib/format";
import { t } from "@/lib/messages";

/**
 * Показател с промяна спрямо предходния период.
 * higherIsBetter = false (напр. разходи): ръстът е в червено.
 * percentPoints: за показатели в проценти промяната е в п.п., не в %.
 */
export function KpiCard({
  label,
  metric,
  format,
  higherIsBetter = true,
  percentPoints = false,
}: {
  label: string;
  metric: MetricComparison<string | number>;
  format: (value: string | number | null) => string;
  higherIsBetter?: boolean;
  percentPoints?: boolean;
}) {
  const changeValue = percentPoints ? metric.change : metric.change_pct;
  const change = toNumber(changeValue);
  const good = change === null || change === 0 ? null : change > 0 === higherIsBetter;
  const changeText = formatSigned(changeValue, percentPoints ? t.dashboard.percentPoints : "%");

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
      <p className="text-sm text-slate-500">{label}</p>
      <p className="mt-1 text-2xl font-semibold text-slate-900 tabular-nums">{format(metric.value)}</p>
      <p className="mt-1 text-xs text-slate-500">
        {change !== null ? (
          <span
            className={`font-medium ${
              good === null ? "text-slate-600" : good ? "text-emerald-700" : "text-red-600"
            }`}
          >
            {changeText}
          </span>
        ) : (
          <span>—</span>
        )}{" "}
        {t.dashboard.vsPrevious}
      </p>
    </div>
  );
}
