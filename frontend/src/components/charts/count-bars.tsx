"use client";

/** Колони „период → брой“ (напр. брой продажби по дни). */
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { formatNumber } from "@/lib/format";

export interface CountPoint {
  label: string;
  period: string;
  value: number;
}

export function CountBars({
  points,
  ariaLabel,
  seriesName,
  color = "#0f766e",
  height = 200,
}: {
  points: CountPoint[];
  ariaLabel: string;
  seriesName: string;
  color?: string;
  height?: number;
}) {
  return (
    <div style={{ height }} role="img" aria-label={ariaLabel}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={points} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
          <CartesianGrid stroke="#e2e8f0" strokeDasharray="3 3" vertical={false} />
          <XAxis dataKey="label" tick={{ fontSize: 12, fill: "#64748b" }} minTickGap={16} />
          <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: "#64748b" }} width={40} />
          <Tooltip
            labelFormatter={(_, payload) => payload?.[0]?.payload?.period ?? ""}
            formatter={(value) => formatNumber(typeof value === "number" ? value : null, 0)}
          />
          <Bar dataKey="value" name={seriesName} fill={color} maxBarSize={28} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
