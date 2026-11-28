// Типове на отговорите на backend (apps/accounts и apps/businesses).

export interface User {
  id: number;
  email: string;
  first_name: string;
  last_name: string;
  created_at: string;
  updated_at: string;
}

export type BusinessRole = "owner" | "editor" | "viewer";

export const BUSINESS_CATEGORIES = [
  "bakery",
  "cafe",
  "restaurant",
  "retail",
  "beauty",
  "services",
  "other",
] as const;
export type BusinessCategory = (typeof BUSINESS_CATEGORIES)[number];

export const CURRENCIES = ["EUR", "BGN", "USD", "GBP"] as const;
export type Currency = (typeof CURRENCIES)[number];

// Както date.weekday() в Python: понеделник = 0 … неделя = 6.
export const WEEKDAYS = [0, 1, 2, 3, 4, 5, 6] as const;
export type Weekday = (typeof WEEKDAYS)[number];

export interface Business {
  id: number;
  name: string;
  category: BusinessCategory;
  description: string;
  city: string;
  country: string;
  currency: Currency;
  working_days: Weekday[];
  my_role: BusinessRole;
  created_at: string;
  updated_at: string;
}

export type BusinessInput = Pick<
  Business,
  "name" | "category" | "description" | "city" | "country" | "currency" | "working_days"
>;

export interface RegisterInput {
  email: string;
  password: string;
  password_confirm: string;
  first_name: string;
  last_name: string;
}

export interface DetailResponse {
  detail: string;
}
