"use client";

/** Сравнение „сега / след промяната“ по няколко показателя (суми във валутата на бизнеса). */
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { formatCompact, formatMoney } from "@/lib/format";
import type { Currency } from "@/lib/types";

export interface CompareRow {
  label: string;
  before: number | null;
  after: number | null;
}

export function CompareBars({
  rows,
  currency,
  beforeName,
  afterName,
  ariaLabel,
  height = 240,
}: {
  rows: CompareRow[];
  currency: Currency;
  beforeName: string;
  afterName: string;
  ariaLabel: string;
  height?: number;
}) {
  return (
    <div style={{ height }} role="img" aria-label={ariaLabel}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
          <CartesianGrid stroke="#e2e8f0" strokeDasharray="3 3" vertical={false} />
          <XAxis dataKey="label" tick={{ fontSize: 12, fill: "#334155" }} />
          <YAxis
            tick={{ fontSize: 12, fill: "#64748b" }}
            tickFormatter={(value: number) => formatCompact(value)}
            width={56}
          />
          <ReferenceLine y={0} stroke="#94a3b8" />
          <Tooltip formatter={(value) => formatMoney(typeof value === "number" ? value : null, currency)} />
          <Legend wrapperStyle={{ fontSize: 12 }} />
          <Bar dataKey="before" name={beforeName} fill="#94a3b8" maxBarSize={36} />
          <Bar dataKey="after" name={afterName} fill="#047857" maxBarSize={36} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
