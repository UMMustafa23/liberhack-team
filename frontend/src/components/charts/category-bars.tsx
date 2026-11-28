"use client";

/** Хоризонтални ленти „категория → сума“ (напр. разходи по категории). */
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { formatCompact, formatMoney, formatPercent } from "@/lib/format";
import type { Currency } from "@/lib/types";

export interface CategoryValue {
  label: string;
  value: number;
  sharePct: number | null;
}

export function CategoryBars({
  items,
  currency,
  color = "#dc2626",
  ariaLabel,
  seriesName,
}: {
  items: CategoryValue[];
  currency: Currency;
  color?: string;
  ariaLabel: string;
  seriesName: string;
}) {
  const height = Math.max(120, items.length * 36 + 24);
  return (
    <div style={{ height }} role="img" aria-label={ariaLabel}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={items} layout="vertical" margin={{ top: 0, right: 16, bottom: 0, left: 0 }}>
          <CartesianGrid stroke="#e2e8f0" strokeDasharray="3 3" horizontal={false} />
          <XAxis
            type="number"
            tick={{ fontSize: 12, fill: "#64748b" }}
            tickFormatter={(value: number) => formatCompact(value)}
          />
          <YAxis
            type="category"
            dataKey="label"
            width={150}
            tick={{ fontSize: 12, fill: "#334155" }}
          />
          <Tooltip
            formatter={(value, _name, item) => {
              const share = (item?.payload as CategoryValue | undefined)?.sharePct ?? null;
              const money = formatMoney(typeof value === "number" ? value : null, currency);
              return share === null ? money : `${money} (${formatPercent(share)})`;
            }}
          />
          <Bar dataKey="value" name={seriesName} fill={color} radius={[0, 4, 4, 0]} maxBarSize={22} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
