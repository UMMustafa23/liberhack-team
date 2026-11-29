/** Всички показатели за периода спрямо предходния (подробната версия на KPI от таблото). */
import { Card } from "@/components/ui";
import type { MetricComparison, Overview } from "@/lib/endpoints/analytics";
import { formatMoney, formatNumber, formatPercent, formatSigned, toNumber } from "@/lib/format";
import { t } from "@/lib/messages";
import type { Currency } from "@/lib/types";

type Kind = "money" | "count" | "percent";

const ROWS: { key: keyof Overview["metrics"]; kind: Kind; higherIsBetter?: boolean }[] = [
  { key: "revenue", kind: "money" },
  { key: "sales_count", kind: "count" },
  { key: "units_sold", kind: "count" },
  { key: "average_sale_value", kind: "money" },
  { key: "expenses_total", kind: "money", higherIsBetter: false },
  { key: "cogs", kind: "money", higherIsBetter: false },
  { key: "gross_profit", kind: "money" },
  { key: "gross_margin_pct", kind: "percent" },
  { key: "net_profit", kind: "money" },
  { key: "net_margin_pct", kind: "percent" },
];

function Change({ metric, kind, higherIsBetter = true }: { metric: MetricComparison<string | number>; kind: Kind; higherIsBetter?: boolean }) {
  // За процентите промяната е в п.п., за останалите — в %.
  const value = kind === "percent" ? metric.change : metric.change_pct;
  const number = toNumber(value);
  if (number === null) return <span className="text-slate-400">—</span>;
  const good = number === 0 ? null : number > 0 === higherIsBetter;
  return (
    <span className={good === null ? "text-slate-600" : good ? "text-emerald-700" : "text-red-600"}>
      {formatSigned(value, kind === "percent" ? t.dashboard.percentPoints : "%")}
    </span>
  );
}

export function MetricsTable({ overview, currency }: { overview: Overview; currency: Currency }) {
  const format = (value: string | number | null, kind: Kind) =>
    kind === "money" ? formatMoney(value, currency) : kind === "percent" ? formatPercent(value) : formatNumber(value, 3);

  return (
    <Card title={t.analytics.metricsTitle}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-slate-200 text-left text-xs uppercase tracking-wide text-slate-500">
              <th className="py-2 pr-4 font-medium">{t.analytics.metric}</th>
              <th className="py-2 pr-4 text-right font-medium">{t.analytics.current}</th>
              <th className="py-2 pr-4 text-right font-medium">{t.analytics.previous}</th>
              <th className="py-2 text-right font-medium">{t.analytics.change}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {ROWS.map((row) => {
              const metric = overview.metrics[row.key] as MetricComparison<string | number>;
              return (
                <tr key={row.key}>
                  <td className="py-2 pr-4 text-slate-700">{t.metrics[row.key]}</td>
                  <td className="py-2 pr-4 text-right font-medium tabular-nums text-slate-900">
                    {format(metric.value, row.kind)}
                  </td>
                  <td className="py-2 pr-4 text-right tabular-nums text-slate-600">
                    {format(metric.previous, row.kind)}
                  </td>
                  <td className="py-2 text-right tabular-nums">
                    <Change metric={metric} kind={row.kind} higherIsBetter={row.higherIsBetter} />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
