"use client";

/**
 * Динамика на приходите, разходите и печалбата (Recharts).
 * Приходите и разходите са колони (разходите често са в отделни дни), печалбата — линия.
 * Липсващите стойности са празнини, не 0.
 */
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { Granularity, SalesPoint } from "@/lib/endpoints/analytics";
import { formatCompact, formatDate, formatMoney, toNumber } from "@/lib/format";
import { t } from "@/lib/messages";
import type { Currency } from "@/lib/types";

export const CHART_COLORS = {
  revenue: "#047857",
  expenses: "#dc2626",
  netProfit: "#2563eb",
} as const;

export function tickLabel(start: string, granularity: Granularity): string {
  const [year, month, day] = start.split("-");
  if (granularity === "month") return `${month}.${year}`;
  return `${day}.${month}`;
}

export function periodLabel(point: SalesPoint, granularity: Granularity): string {
  if (granularity === "day" || point.start === point.end) return formatDate(point.start);
  return `${formatDate(point.start)} – ${formatDate(point.end)}`;
}

export function TrendChart({
  points,
  granularity,
  currency,
  height = 280,
}: {
  points: SalesPoint[];
  granularity: Granularity;
  currency: Currency;
  height?: number;
}) {
  const data = points.map((point) => ({
    label: tickLabel(point.start, granularity),
    period: periodLabel(point, granularity),
    revenue: toNumber(point.revenue),
    expenses: toNumber(point.expenses),
    netProfit: toNumber(point.net_profit),
  }));
  const hasData = data.some((d) => d.revenue !== null || d.expenses !== null);

  if (!hasData) {
    return (
      <div
        className="flex items-center justify-center rounded-xl bg-slate-50 text-sm text-slate-500"
        style={{ height }}
      >
        {t.chart.noData}
      </div>
    );
  }

  return (
    <div style={{ height }} role="img" aria-label={t.dashboard.trendTitle}>
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
          <CartesianGrid stroke="#e2e8f0" strokeDasharray="3 3" vertical={false} />
          <XAxis dataKey="label" tick={{ fontSize: 12, fill: "#64748b" }} minTickGap={16} />
          <YAxis
            tick={{ fontSize: 12, fill: "#64748b" }}
            tickFormatter={(value: number) => formatCompact(value)}
            width={56}
          />
          <ReferenceLine y={0} stroke="#94a3b8" />
          <Tooltip
            labelFormatter={(_, payload) => payload?.[0]?.payload?.period ?? ""}
            formatter={(value) => formatMoney(typeof value === "number" ? value : null, currency)}
          />
          <Legend wrapperStyle={{ fontSize: 12 }} />
          <Bar dataKey="revenue" name={t.chart.revenue} fill={CHART_COLORS.revenue} maxBarSize={28} />
          <Bar dataKey="expenses" name={t.chart.expenses} fill={CHART_COLORS.expenses} maxBarSize={28} />
          <Line
            type="linear"
            dataKey="netProfit"
            name={t.chart.netProfit}
            stroke={CHART_COLORS.netProfit}
            strokeWidth={2}
            dot={{ r: 2 }}
            connectNulls={false}
          />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
