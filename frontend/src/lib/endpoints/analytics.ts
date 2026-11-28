/** Показатели и Business Health Score (само четене, роля viewer и нагоре). */
import { request } from "@/lib/api";
import type { Currency } from "@/lib/types";
import { businessPath, type Decimal, type IsoDate, type Period } from "./common";
import type { ExpenseCategory } from "./data";

export interface PeriodQuery {
  date_from: IsoDate;
  date_to: IsoDate;
}

export interface MetricComparison<V = Decimal> {
  value: V | null;
  previous: V | null;
  change: V | null;
  change_pct: Decimal | null;
}

export const OVERVIEW_WARNINGS = [
  "no_sales_in_period",
  "no_expenses_in_period",
  "no_cost_data",
  "partial_cost_coverage",
  "products_without_cost",
  "period_starts_before_first_sale",
  "no_sales_in_previous_period",
] as const;
export type OverviewWarning = (typeof OVERVIEW_WARNINGS)[number];

export interface Overview {
  currency: Currency;
  period: Period;
  previous_period: Period;
  metrics: {
    revenue: MetricComparison;
    sales_count: MetricComparison<number>;
    units_sold: MetricComparison;
    average_sale_value: MetricComparison;
    expenses_total: MetricComparison;
    cogs: MetricComparison;
    gross_profit: MetricComparison;
    gross_margin_pct: MetricComparison;
    net_profit: MetricComparison;
    net_margin_pct: MetricComparison;
  };
  expenses_by_category: {
    category: ExpenseCategory;
    amount: Decimal | null;
    share_pct: Decimal | null;
  }[];
  data_completeness: {
    has_sales: boolean;
    has_expenses: boolean;
    cost_coverage_pct: Decimal | null;
    products_without_cost: number;
    sold_products_without_cost: number;
    first_sale_date: IsoDate | null;
    last_sale_date: IsoDate | null;
    first_expense_date: IsoDate | null;
    last_expense_date: IsoDate | null;
    warnings: string[];
  };
}

export type Granularity = "day" | "week" | "month";

export interface SalesPoint {
  start: IsoDate;
  end: IsoDate;
  revenue: Decimal | null;
  sales_count: number;
  units_sold: Decimal | null;
  expenses: Decimal | null;
  net_profit: Decimal | null;
  has_sales: boolean;
  has_expenses: boolean;
}

export interface SalesTimeseries {
  currency: Currency;
  period: Period;
  granularity: Granularity;
  points: SalesPoint[];
}

export interface TopProduct {
  product_id: number;
  name: string;
  is_active: boolean;
  has_cost: boolean;
  revenue: Decimal;
  revenue_share_pct: Decimal | null;
  units_sold: Decimal;
  sales_count: number;
  gross_profit: Decimal | null;
  gross_margin_pct: Decimal | null;
}

export interface TopProducts {
  currency: Currency;
  period: Period;
  total_revenue: Decimal | null;
  products_sold: number;
  results: TopProduct[];
}

export const HEALTH_COMPONENTS = [
  "sales",
  "expenses",
  "profitability",
  "sales_trend",
  "customer_rating",
] as const;
export type HealthComponentName = (typeof HEALTH_COMPONENTS)[number];

export type HealthStatus = "good" | "needs_improvement" | "high_risk" | "insufficient_data";
export type HealthUnit = "percent" | "percentage_points" | "rating";

export interface HealthComponent {
  component: HealthComponentName;
  metric: string;
  unit: HealthUnit;
  value: Decimal | null;
  score: Decimal | null;
  weight_pct: Decimal;
  effective_weight_pct: Decimal | null;
  contribution: Decimal | null;
  thresholds: { bad: Decimal; good: Decimal };
  available: boolean;
  excluded_reason: string | null;
}

export interface HealthScore {
  currency: Currency;
  period: Period;
  overall_score: Decimal | null;
  status: HealthStatus;
  components: HealthComponent[];
  factors: {
    component: HealthComponentName;
    code: string;
    direction: "positive" | "negative";
    impact: Decimal;
  }[];
  data_completeness: {
    completeness_pct: Decimal;
    min_completeness_pct: Decimal;
  };
}

const analytics = (businessId: number, path: string) =>
  businessPath(businessId, `analytics/${path}`);

export const analyticsApi = {
  overview: (businessId: number, period: PeriodQuery, signal?: AbortSignal) =>
    request<Overview>(analytics(businessId, "overview/"), { query: { ...period }, signal }),
  sales: (
    businessId: number,
    period: PeriodQuery,
    granularity: Granularity,
    signal?: AbortSignal,
  ) =>
    request<SalesTimeseries>(analytics(businessId, "sales/"), {
      query: { ...period, granularity },
      signal,
    }),
  topProducts: (businessId: number, period: PeriodQuery, limit: number, signal?: AbortSignal) =>
    request<TopProducts>(analytics(businessId, "products/"), {
      query: { ...period, limit },
      signal,
    }),
  healthScore: (businessId: number, period: PeriodQuery, signal?: AbortSignal) =>
    request<HealthScore>(analytics(businessId, "health-score/"), { query: { ...period }, signal }),
};
