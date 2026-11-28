/**
 * Подробен разбор на Business Health Score: стойност, прагове, тегла, точки и принос
 * на всеки компонент и основните фактори. На таблото е само кратката карта.
 */
import { Badge, Card } from "@/components/ui";
import type { HealthComponent, HealthScore } from "@/lib/endpoints/analytics";
import { formatNumber, formatPercent, formatSigned } from "@/lib/format";
import { fill, lookup, t } from "@/lib/messages";

function formatValue(item: HealthComponent, value: string | null): string {
  if (item.unit === "rating") return value === null ? "—" : `${formatNumber(value, 2)} / 5`;
  if (item.unit === "percentage_points") return formatSigned(value, t.dashboard.percentPoints);
  if (item.component === "sales_trend") return formatSigned(value, "%");
  return formatPercent(value);
}

const STATUS_TONE = {
  good: "green",
  needs_improvement: "amber",
  high_risk: "red",
  insufficient_data: "neutral",
} as const;

export function HealthBreakdown({ health }: { health: HealthScore }) {
  return (
    <Card
      title={t.analytics.healthTitle}
      actions={
        <div className="flex items-center gap-2">
          <span className="text-2xl font-bold tabular-nums text-slate-900">
            {health.overall_score === null ? "—" : formatNumber(health.overall_score, 0)}
          </span>
          <Badge tone={STATUS_TONE[health.status]}>{t.health.status[health.status]}</Badge>
        </div>
      }
    >
      {health.status === "insufficient_data" && (
        <p className="mb-3 rounded-lg bg-slate-50 px-3 py-2 text-sm text-slate-600">
          {fill(t.health.insufficient, {
            pct: formatNumber(health.data_completeness.completeness_pct, 0),
            min: formatNumber(health.data_completeness.min_completeness_pct, 0),
          })}
        </p>
      )}
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-slate-200 text-left text-xs uppercase tracking-wide text-slate-500">
              <th className="py-2 pr-3 font-medium">{t.analytics.component}</th>
              <th className="py-2 pr-3 text-right font-medium">{t.analytics.value}</th>
              <th className="py-2 pr-3 text-right font-medium">{t.analytics.thresholds}</th>
              <th className="py-2 pr-3 text-right font-medium">{t.analytics.weight}</th>
              <th className="py-2 pr-3 text-right font-medium">{t.analytics.effectiveWeight}</th>
              <th className="py-2 pr-3 text-right font-medium">{t.analytics.score}</th>
              <th className="py-2 text-right font-medium">{t.analytics.contribution}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {health.components.map((item) => (
              <tr key={item.component} className={item.available ? undefined : "text-slate-400"}>
                <td className="py-2 pr-3">
                  <span className="font-medium text-slate-800">{t.health.components[item.component]}</span>
                  <span className="block text-xs text-slate-500">
                    {item.available
                      ? t.health.metrics[item.component]
                      : `${t.health.excluded}: ${lookup(t.health.reasons, item.excluded_reason) ?? "—"}`}
                  </span>
                </td>
                <td className="py-2 pr-3 text-right tabular-nums">{formatValue(item, item.value)}</td>
                <td className="py-2 pr-3 text-right tabular-nums text-slate-600">
                  {formatValue(item, item.thresholds.bad)} → {formatValue(item, item.thresholds.good)}
                </td>
                <td className="py-2 pr-3 text-right tabular-nums">{formatPercent(item.weight_pct, 0)}</td>
                <td className="py-2 pr-3 text-right tabular-nums">{formatPercent(item.effective_weight_pct)}</td>
                <td className="py-2 pr-3 text-right tabular-nums">{formatNumber(item.score, 1)}</td>
                <td className="py-2 text-right font-medium tabular-nums">{formatNumber(item.contribution, 1)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <h3 className="mt-5 text-sm font-semibold text-slate-900">{t.analytics.factorsTitle}</h3>
      {health.factors.length === 0 ? (
        <p className="mt-1 text-sm text-slate-500">{t.analytics.noFactors}</p>
      ) : (
        <ul className="mt-2 flex flex-wrap gap-2">
          {health.factors.map((factor) => (
            <li key={factor.component}>
              <Badge tone={factor.direction === "positive" ? "green" : "red"}>
                {t.health.components[factor.component]} ·{" "}
                {factor.direction === "positive" ? t.analytics.factorPositive : t.analytics.factorNegative}{" "}
                ({formatSigned(factor.impact, t.dashboard.pointsUnit)})
              </Badge>
            </li>
          ))}
        </ul>
      )}
      <p className="mt-4 text-xs text-slate-500">{t.health.formula}</p>
    </Card>
  );
}
