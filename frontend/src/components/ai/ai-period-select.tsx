"use client";

/** Избор на период за AI анализ: последните N дни (до 365, както приема API). */
import type { PeriodQuery } from "@/lib/endpoints/analytics";
import { addDays, today } from "@/lib/format";
import { lookup, t } from "@/lib/messages";

export const AI_PERIOD_OPTIONS = [7, 30, 90, 365] as const;
export type AiPeriodDays = (typeof AI_PERIOD_OPTIONS)[number];

export function lastDaysPeriod(days: number): PeriodQuery {
  const to = today();
  return { date_from: addDays(to, -(days - 1)), date_to: to };
}

export function AiPeriodSelect({
  value,
  onChange,
  disabled,
  label = t.ai.period,
}: {
  value: AiPeriodDays;
  onChange: (days: AiPeriodDays) => void;
  disabled?: boolean;
  label?: string;
}) {
  return (
    <label className="flex items-center gap-2 text-sm text-slate-600">
      {label}
      <select
        value={value}
        disabled={disabled}
        onChange={(event) => onChange(Number(event.target.value) as AiPeriodDays)}
        className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm text-slate-900 outline-none focus:border-emerald-600 disabled:bg-slate-100"
      >
        {AI_PERIOD_OPTIONS.map((days) => (
          <option key={days} value={days}>
            {lookup(t.ai.periodOptions, String(days)) ?? days}
          </option>
        ))}
      </select>
    </label>
  );
}
