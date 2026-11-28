// Общи типове за отговорите на API на бизнес данните.

/** Decimal от backend — винаги низ в JSON (напр. "12.50"). */
export type Decimal = string;

/** Дата YYYY-MM-DD (по Europe/Sofia). */
export type IsoDate = string;

export interface Page<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface Period {
  date_from: IsoDate;
  date_to: IsoDate;
  days: number;
}

export const DATA_SOURCES = ["manual", "import", "integration"] as const;
export type DataSource = (typeof DATA_SOURCES)[number];

/** Префикс на всички ресурси на бизнеса. */
export function businessPath(businessId: number, path: string): string {
  return `/businesses/${businessId}/${path}`;
}
