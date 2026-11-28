"use client";

import type { ReactNode } from "react";

import { inputClass } from "@/components/ui";
import { DATA_SOURCES } from "@/lib/endpoints/common";
import { t } from "@/lib/messages";

const compact = `${inputClass} mt-0.5 py-1.5 text-sm`;

export function FilterField({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="block text-xs font-medium text-slate-600">
      {label}
      {children}
    </label>
  );
}

export function DateFilter({
  label,
  value,
  onChange,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <FilterField label={label}>
      <input
        type="date"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className={compact}
      />
    </FilterField>
  );
}

export function SelectFilter({
  label,
  value,
  onChange,
  options,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: readonly { value: string; label: string }[];
}) {
  return (
    <FilterField label={label}>
      <select value={value} onChange={(event) => onChange(event.target.value)} className={compact}>
        <option value="">{t.data.all}</option>
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </FilterField>
  );
}

export function TextFilter({
  label,
  value,
  onChange,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <FilterField label={label}>
      <input
        type="search"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className={compact}
      />
    </FilterField>
  );
}

export const SOURCE_OPTIONS = DATA_SOURCES.map((value) => ({ value, label: t.sources[value] ?? value }));

export interface DateRange {
  date_from: string;
  date_to: string;
}

/** „От дата“ и „До дата“ заедно. */
export function DateRangeFilter<F extends DateRange>({
  filters,
  setFilters,
}: {
  filters: F;
  setFilters: (filters: F) => void;
}) {
  return (
    <>
      <DateFilter
        label={t.data.dateFrom}
        value={filters.date_from}
        onChange={(date_from) => setFilters({ ...filters, date_from })}
      />
      <DateFilter
        label={t.data.dateTo}
        value={filters.date_to}
        onChange={(date_to) => setFilters({ ...filters, date_to })}
      />
    </>
  );
}

/** Стойност от FormData като низ без интервали в краищата. */
export function formText(form: FormData, name: string): string {
  return String(form.get(name) ?? "").trim();
}
