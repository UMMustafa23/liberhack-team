/**
 * Форматиране за показване (bg-BG) и дати по часовата зона на backend (Europe/Sofia).
 * „Няма данни“ (null) се показва като „—“, никога като 0.
 */
import type { Currency } from "@/lib/types";

export const TIME_ZONE = "Europe/Sofia";
export const EMPTY = "—";

type Numeric = string | number | null | undefined;

export function toNumber(value: Numeric): number | null {
  if (value === null || value === undefined || value === "") return null;
  const parsed = typeof value === "number" ? value : Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

const moneyFormats = new Map<string, Intl.NumberFormat>();

export function formatMoney(value: Numeric, currency: Currency): string {
  const number = toNumber(value);
  if (number === null) return EMPTY;
  let format = moneyFormats.get(currency);
  if (!format) {
    format = new Intl.NumberFormat("bg-BG", {
      style: "currency",
      currency,
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    });
    moneyFormats.set(currency, format);
  }
  return format.format(number);
}

/** Кратка сума за осите на графиките (напр. „1,2 хил.“). */
export function formatCompact(value: number): string {
  return new Intl.NumberFormat("bg-BG", { notation: "compact", maximumFractionDigits: 1 }).format(
    value,
  );
}

export function formatNumber(value: Numeric, maximumFractionDigits = 2): string {
  const number = toNumber(value);
  if (number === null) return EMPTY;
  return new Intl.NumberFormat("bg-BG", { maximumFractionDigits }).format(number);
}

export function formatPercent(value: Numeric, digits = 1): string {
  const number = toNumber(value);
  if (number === null) return EMPTY;
  return `${new Intl.NumberFormat("bg-BG", { maximumFractionDigits: digits }).format(number)} %`;
}

/** Промяна със знак: „+12,5 %“ или „−3 п.п.“. */
export function formatSigned(value: Numeric, suffix: string, digits = 1): string {
  const number = toNumber(value);
  if (number === null) return EMPTY;
  const abs = new Intl.NumberFormat("bg-BG", { maximumFractionDigits: digits }).format(
    Math.abs(number),
  );
  const sign = number > 0 ? "+" : number < 0 ? "−" : "";
  return `${sign}${abs} ${suffix}`;
}

/** YYYY-MM-DD → „29.11.2026“. */
export function formatDate(value: string | null | undefined): string {
  if (!value) return EMPTY;
  const [year, month, day] = value.slice(0, 10).split("-");
  return year && month && day ? `${day}.${month}.${year}` : value;
}

/** ISO дата и час → „29.11.2026, 14:30“ по Europe/Sofia. */
export function formatDateTime(value: string | null | undefined): string {
  if (!value) return EMPTY;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("bg-BG", {
    timeZone: TIME_ZONE,
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

function zonedParts(date: Date): Record<string, string> {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: TIME_ZONE,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).formatToParts(date);
  return Object.fromEntries(parts.map((part) => [part.type, part.value]));
}

/** Днешната дата (YYYY-MM-DD) по Europe/Sofia. */
export function today(): string {
  const p = zonedParts(new Date());
  return `${p.year}-${p.month}-${p.day}`;
}

/** ISO дата и час → стойност за <input type="datetime-local"> по Europe/Sofia. */
export function toLocalInput(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  const p = zonedParts(date);
  return `${p.year}-${p.month}-${p.day}T${p.hour}:${p.minute}`;
}

/** Сегашният момент за <input type="datetime-local"> по Europe/Sofia. */
export function nowLocalInput(): string {
  return toLocalInput(new Date().toISOString());
}

/** Добавя дни към YYYY-MM-DD (без часови зони — само календарни дни). */
export function addDays(isoDate: string, days: number): string {
  const date = new Date(`${isoDate}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

/** Брой дни между две дати, включително. */
export function daysBetween(from: string, to: string): number {
  const ms = Date.parse(`${to}T00:00:00Z`) - Date.parse(`${from}T00:00:00Z`);
  return Math.round(ms / 86_400_000) + 1;
}

export function isIsoDate(value: string | null | undefined): value is string {
  return !!value && /^\d{4}-\d{2}-\d{2}$/.test(value) && !Number.isNaN(Date.parse(value));
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${formatNumber(bytes / 1024, 1)} KB`;
  return `${formatNumber(bytes / (1024 * 1024), 1)} MB`;
}
