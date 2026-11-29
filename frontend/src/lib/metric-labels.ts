/**
 * Имена и формат на показателите, които AI отговорите цитират (metric_keys).
 * Ключовете идват от backend (services/ai/mentor.py, services/recommendations/signals.py,
 * services/ai/reviews.py); непознат ключ се показва както е.
 */
import type { MetricValue } from "@/lib/endpoints/ai";
import { formatMoney, formatNumber, formatPercent, formatSigned } from "@/lib/format";
import { lookup, t } from "@/lib/messages";
import type { Currency } from "@/lib/types";

type Kind = "money" | "percent" | "pp" | "change_pct" | "count" | "score" | "rating" | "text";

const BASE: Record<string, { label: string; kind: Kind }> = {
  revenue: { label: t.metrics.revenue, kind: "money" },
  sales_count: { label: t.metrics.sales_count, kind: "count" },
  units_sold: { label: t.metrics.units_sold, kind: "count" },
  average_sale_value: { label: t.metrics.average_sale_value, kind: "money" },
  expenses_total: { label: t.metrics.expenses_total, kind: "money" },
  cogs: { label: t.metrics.cogs, kind: "money" },
  gross_profit: { label: t.metrics.gross_profit, kind: "money" },
  gross_margin_pct: { label: t.metrics.gross_margin_pct, kind: "percent" },
  net_profit: { label: t.metrics.net_profit, kind: "money" },
  net_margin_pct: { label: t.metrics.net_margin_pct, kind: "percent" },
  cost_coverage_pct: { label: t.metrics.cost_coverage_pct, kind: "percent" },
  health_overall_score: { label: t.metrics.health_overall_score, kind: "score" },
  health_status: { label: t.metrics.health_status, kind: "text" },
  health_completeness_pct: { label: t.metrics.health_completeness_pct, kind: "percent" },
  pricing_target_margin_pct: { label: t.metrics.pricing_target_margin_pct, kind: "percent" },
  products_below_cost: { label: t.metrics.products_below_cost, kind: "count" },
  products_below_target_margin: { label: t.metrics.products_below_target_margin, kind: "count" },
  products_without_cost: { label: t.metrics.products_without_cost, kind: "count" },
  sold_products_without_cost: { label: t.metrics.sold_products_without_cost, kind: "count" },
  review_complaints: { label: t.metrics.review_complaints, kind: "count" },
  reviews_count: { label: t.metrics.reviews_count, kind: "count" },
  reviews_with_text: { label: t.metrics.reviews_with_text, kind: "count" },
  reviews_analyzed: { label: t.metrics.reviews_analyzed, kind: "count" },
  average_rating: { label: t.metrics.average_rating, kind: "rating" },
};

function describe(key: string): { label: string; kind: Kind } {
  const base = BASE[key];
  if (base) return base;

  let match = /^(.+)_(previous|change_pct|change_pp)$/.exec(key);
  const compared = match?.[1] ? BASE[match[1]] : undefined;
  if (match && compared) {
    if (match[2] === "previous") return { label: `${compared.label} (${t.metrics.previous})`, kind: compared.kind };
    return {
      label: `${compared.label} — ${t.metrics.change}`,
      kind: match[2] === "change_pp" ? "pp" : "change_pct",
    };
  }

  match = /^expenses_([a-z]+?)(_share_pct)?$/.exec(key);
  const category = lookup(t.expenseCategories, match?.[1]);
  if (match && category) {
    return match[2]
      ? { label: `${t.metrics.expensesShare}: ${category}`, kind: "percent" }
      : { label: `${t.metrics.expenses}: ${category}`, kind: "money" };
  }

  match = /^health_([a-z_]+)_(score|value)$/.exec(key);
  const name = match?.[1] ?? "";
  const component = lookup(t.health.components, name);
  if (match && component) {
    if (match[2] === "score") return { label: `${component} (${t.health.score})`, kind: "score" };
    const kind: Kind =
      name === "customer_rating"
        ? "rating"
        : name === "expenses"
          ? "pp"
          : name === "sales_trend"
            ? "change_pct"
            : "percent";
    return { label: component, kind };
  }

  match = /^rating_([1-5])_count$/.exec(key);
  if (match) return { label: `${t.metrics.ratingCount} ${match[1]} ★`, kind: "count" };

  return { label: key, kind: "text" };
}

export function metricLabel(key: string): string {
  return describe(key).label;
}

export function formatMetric(key: string, value: MetricValue | undefined, currency: Currency): string {
  if (value === undefined || value === null || value === "") return "—";
  const { kind } = describe(key);
  switch (kind) {
    case "money":
      return formatMoney(value, currency);
    case "percent":
      return formatPercent(value);
    case "pp":
      return formatSigned(value, t.dashboard.percentPoints);
    case "change_pct":
      return formatSigned(value, "%");
    case "count":
      return formatNumber(value, 3);
    case "score":
      return `${formatNumber(value, 0)} / 100`;
    case "rating":
      return `${formatNumber(value, 2)} / 5`;
    default:
      if (key === "health_status" && typeof value === "string") {
        return lookup(t.health.status, value) ?? value;
      }
      return String(value);
  }
}
