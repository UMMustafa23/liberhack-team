/**
 * Business Health Score с прозрачна формула: всеки компонент показва стойността си,
 * точките, теглото и приноса към общата оценка, или защо не участва.
 */
import { Badge, Card } from "@/components/ui";
import type { HealthComponent, HealthScore, HealthStatus, HealthUnit } from "@/lib/endpoints/analytics";
import { formatNumber, formatPercent, formatSigned, toNumber } from "@/lib/format";
import { fill, t } from "@/lib/messages";

const STATUS_TONE = {
  good: "green",
  needs_improvement: "amber",
  high_risk: "red",
  insufficient_data: "neutral",
} as const satisfies Record<HealthStatus, string>;

const SCORE_COLOR: Record<HealthStatus, string> = {
  good: "text-emerald-700",
  needs_improvement: "text-amber-600",
  high_risk: "text-red-600",
  insufficient_data: "text-slate-400",
};

function formatMetric(value: string | null, unit: HealthUnit): string {
  if (unit === "rating") return value === null ? "—" : `${formatNumber(value, 2)} / 5`;
  if (unit === "percentage_points") return formatSigned(value, t.dashboard.percentPoints);
  return formatPercent(value);
}

function ComponentRow({ item }: { item: HealthComponent }) {
  const score = toNumber(item.score);
  const label = t.health.components[item.component] ?? item.component;
  // Промяната на приходите е със знак, останалите проценти — без.
  const metric =
    item.component === "sales_trend" ? formatSigned(item.value, "%") : formatMetric(item.value, item.unit);

  return (
    <li className="py-2.5">
      <div className="flex items-baseline justify-between gap-3 text-sm">
        <span className="font-medium text-slate-800">{label}</span>
        <span className="text-xs text-slate-500">
          {t.health.weight} {formatPercent(item.effective_weight_pct ?? item.weight_pct, 0)}
        </span>
      </div>
      {item.available && score !== null ? (
        <>
          <div className="mt-1.5 h-2 rounded-full bg-slate-100" aria-hidden>
            <div
              className={`h-2 rounded-full ${
                score >= 70 ? "bg-emerald-600" : score >= 40 ? "bg-amber-500" : "bg-red-500"
              }`}
              style={{ width: `${Math.min(100, Math.max(0, score))}%` }}
            />
          </div>
          <p className="mt-1 text-xs text-slate-500">
            {t.health.metrics[item.component]}: <span className="text-slate-700">{metric}</span> ·{" "}
            {formatNumber(item.score, 0)} {t.health.score} · {t.health.contribution}{" "}
            {formatNumber(item.contribution, 1)} {t.dashboard.pointsUnit} ·{" "}
            {fill(t.health.thresholds, item.thresholds)}
          </p>
        </>
      ) : (
        <p className="mt-1 text-xs text-slate-500">
          {t.health.excluded}: {(item.excluded_reason && t.health.reasons[item.excluded_reason]) || "—"}
        </p>
      )}
    </li>
  );
}

export function HealthScoreCard({ health }: { health: HealthScore }) {
  const insufficient = health.status === "insufficient_data";
  return (
    <Card title={t.health.title}>
      <div className="flex items-center gap-4">
        <p className={`text-5xl font-bold tabular-nums ${SCORE_COLOR[health.status]}`}>
          {health.overall_score === null ? "—" : formatNumber(health.overall_score, 0)}
        </p>
        <div>
          <p className="text-xs text-slate-500">{t.health.outOf}</p>
          <Badge tone={STATUS_TONE[health.status]}>{t.health.status[health.status]}</Badge>
        </div>
      </div>
      {insufficient && (
        <p className="mt-3 rounded-lg bg-slate-50 px-3 py-2 text-sm text-slate-600">
          {fill(t.health.insufficient, {
            pct: formatNumber(health.data_completeness.completeness_pct, 0),
            min: formatNumber(health.data_completeness.min_completeness_pct, 0),
          })}
        </p>
      )}
      <ul className="mt-3 divide-y divide-slate-100">
        {health.components.map((item) => (
          <ComponentRow key={item.component} item={item} />
        ))}
      </ul>
      <p className="mt-3 text-xs text-slate-500">{t.health.formula}</p>
    </Card>
  );
}
