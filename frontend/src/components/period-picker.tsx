"use client";

/**
 * Избор на период за показателите. Периодът е в адреса (?from=&to=), за да
 * оцелява при презареждане и да може да се сподели линк.
 */
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState, type FormEvent } from "react";

import { ActionButton, FormError, inputClass } from "@/components/ui";
import type { PeriodQuery } from "@/lib/endpoints/analytics";
import { addDays, daysBetween, isIsoDate, today } from "@/lib/format";
import { t } from "@/lib/messages";

/** Най-дългият период, който API приема (MAX_PERIOD_DAYS в backend). */
export const MAX_PERIOD_DAYS = 3660;
const DEFAULT_DAYS = 30;

const PRESETS = [
  { days: 7, label: t.period.last7 },
  { days: 30, label: t.period.last30 },
  { days: 90, label: t.period.last90 },
  { days: 365, label: t.period.last365 },
] as const;

function lastDays(days: number): PeriodQuery {
  const to = today();
  return { date_from: addDays(to, -(days - 1)), date_to: to };
}

export function usePeriod(): {
  period: PeriodQuery;
  setPeriod: (period: PeriodQuery) => void;
} {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const from = params.get("from");
  const to = params.get("to");

  const period =
    isIsoDate(from) && isIsoDate(to) && from <= to && daysBetween(from, to) <= MAX_PERIOD_DAYS
      ? { date_from: from, date_to: to }
      : lastDays(DEFAULT_DAYS);

  function setPeriod(next: PeriodQuery) {
    const query = new URLSearchParams(params.toString());
    query.set("from", next.date_from);
    query.set("to", next.date_to);
    router.replace(`${pathname}?${query.toString()}`, { scroll: false });
  }

  return { period, setPeriod };
}

export function PeriodPicker({
  period,
  onChange,
}: {
  period: PeriodQuery;
  onChange: (period: PeriodQuery) => void;
}) {
  const end = today();
  const activePreset =
    period.date_to === end ? PRESETS.find((p) => daysBetween(period.date_from, end) === p.days) : undefined;
  const [customOpen, setCustomOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const showCustom = customOpen || !activePreset;

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const from = String(form.get("from") ?? "");
    const to = String(form.get("to") ?? "");
    if (!isIsoDate(from) || !isIsoDate(to) || from > to) {
      setError(t.period.invalid);
      return;
    }
    if (daysBetween(from, to) > MAX_PERIOD_DAYS) {
      setError(t.period.tooLong);
      return;
    }
    setError(null);
    onChange({ date_from: from, date_to: to });
  }

  return (
    <div className="flex flex-col items-end gap-2">
      <div role="group" aria-label={t.period.label} className="flex flex-wrap gap-1">
        {PRESETS.map((preset) => {
          const active = !customOpen && activePreset?.days === preset.days;
          return (
            <button
              key={preset.days}
              type="button"
              aria-pressed={active}
              onClick={() => {
                setCustomOpen(false);
                setError(null);
                onChange(lastDays(preset.days));
              }}
              className={`rounded-lg border px-3 py-1.5 text-sm font-medium transition ${
                active
                  ? "border-emerald-700 bg-emerald-700 text-white"
                  : "border-slate-300 bg-white text-slate-700 hover:border-emerald-600"
              }`}
            >
              {preset.label}
            </button>
          );
        })}
        <button
          type="button"
          aria-pressed={showCustom}
          onClick={() => setCustomOpen(true)}
          className={`rounded-lg border px-3 py-1.5 text-sm font-medium transition ${
            showCustom
              ? "border-emerald-700 bg-emerald-700 text-white"
              : "border-slate-300 bg-white text-slate-700 hover:border-emerald-600"
          }`}
        >
          {t.period.custom}
        </button>
      </div>
      {showCustom && (
        <form
          // Нов key при смяна на периода връща полетата към текущите стойности.
          key={`${period.date_from}-${period.date_to}`}
          onSubmit={onSubmit}
          noValidate
          className="flex flex-wrap items-end gap-2"
        >
          <label className="text-xs text-slate-600">
            {t.period.from}
            <input
              type="date"
              name="from"
              defaultValue={period.date_from}
              max={end}
              className={`${inputClass} mt-0.5 py-1.5 text-sm`}
            />
          </label>
          <label className="text-xs text-slate-600">
            {t.period.to}
            <input
              type="date"
              name="to"
              defaultValue={period.date_to}
              className={`${inputClass} mt-0.5 py-1.5 text-sm`}
            />
          </label>
          <ActionButton type="submit" variant="secondary">
            {t.period.apply}
          </ActionButton>
        </form>
      )}
      <FormError message={error} />
    </div>
  );
}
