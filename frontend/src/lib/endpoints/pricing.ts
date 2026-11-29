/**
 * Ценови асистент (само изчисления, цените не се променят).
 * Достъпен за всички роли, включително viewer.
 */
import { request } from "@/lib/api";
import type { Currency } from "@/lib/types";
import type { PeriodQuery } from "./analytics";
import { businessPath, type Decimal, type Period } from "./common";

export const PRICING_STATUSES = [
  "below_cost",
  "below_target",
  "on_target",
  "zero_price",
  "no_cost",
] as const;
export type PricingStatus = (typeof PRICING_STATUSES)[number];
export type PricingOrder = "margin" | "name" | "units";

export const DEFAULT_TARGET_MARGIN = "30";

export interface UnitEconomics {
  price: Decimal;
  unit_cost: Decimal | null;
  unit_profit: Decimal | null;
  gross_margin_pct: Decimal | null;
  markup_pct: Decimal | null;
}

export interface TargetPricing {
  target_margin_pct: Decimal;
  target_price: Decimal | null;
  target_unit_profit: Decimal | null;
  target_margin_actual_pct: Decimal | null;
  price_change_to_target: Decimal | null;
  price_change_to_target_pct: Decimal | null;
}

export interface PricingItem extends UnitEconomics, TargetPricing {
  product_id: number;
  name: string;
  category: string;
  is_active: boolean;
  has_cost: boolean;
  status: PricingStatus;
  history: {
    units_sold: Decimal | null;
    sales_count: number;
    revenue: Decimal | null;
    average_sale_price: Decimal | null;
    gross_profit: Decimal | null;
  };
}

export interface PricingOverview {
  currency: Currency;
  period: Period;
  target_margin_pct: Decimal;
  order_by: PricingOrder;
  summary: { products_total: number; by_status: Record<PricingStatus, number> };
  results: PricingItem[];
  warnings: string[];
}

export interface PricingQuery extends PeriodQuery {
  target_margin_pct: string;
  include_inactive: boolean;
  order_by: PricingOrder;
}

export interface SimulationInput extends PeriodQuery {
  product_id: number;
  new_price: string;
  unit_cost?: string | null;
  target_margin_pct: string;
}

export interface PriceSimulation {
  currency: Currency;
  period: Period;
  product: { product_id: number; name: string; is_active: boolean };
  cost_source: "product" | "override" | null;
  current: UnitEconomics;
  simulated: UnitEconomics & { status: PricingStatus };
  target: TargetPricing;
  change: {
    price_change: Decimal;
    price_change_pct: Decimal | null;
    unit_profit_change: Decimal | null;
    /** В процентни пунктове. */
    gross_margin_change: Decimal | null;
  };
  impact: {
    units_sold: Decimal;
    revenue_current: Decimal;
    revenue_simulated: Decimal;
    revenue_change: Decimal;
    gross_profit_current: Decimal | null;
    gross_profit_simulated: Decimal | null;
    gross_profit_change: Decimal | null;
    gross_profit_change_pct: Decimal | null;
    break_even_units: Decimal | null;
    break_even_volume_change_pct: Decimal | null;
  } | null;
  assumptions: string[];
  warnings: string[];
}

const pricing = (businessId: number, path = "") => businessPath(businessId, `analytics/pricing/${path}`);

export const pricingApi = {
  overview: (businessId: number, query: PricingQuery, signal?: AbortSignal) =>
    request<PricingOverview>(pricing(businessId), { query: { ...query }, signal }),
  simulate: (businessId: number, input: SimulationInput, signal?: AbortSignal) =>
    request<PriceSimulation>(pricing(businessId, "simulate/"), { method: "POST", body: input, signal }),
};
