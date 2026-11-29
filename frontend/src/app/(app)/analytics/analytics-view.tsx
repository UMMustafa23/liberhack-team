"use client";

import { useState } from "react";

import { HealthBreakdown } from "@/components/analytics/health-breakdown";
import { MetricsTable } from "@/components/analytics/metrics-table";
import { ProductsTable } from "@/components/analytics/products-table";
import { CategoryBars } from "@/components/charts/category-bars";
import { CountBars } from "@/components/charts/count-bars";
import { periodLabel, tickLabel, TrendChart } from "@/components/charts/trend-chart";
import { DataWarnings } from "@/components/dashboard/panels";
import { PeriodPicker, usePeriod } from "@/components/period-picker";
import { QuerySection } from "@/components/query-section";
import { Card, EmptyState, PageHeader } from "@/components/ui";
import {
  analyticsApi,
  granularityFor,
  MAX_DAYS_FOR_GRANULARITY,
  type Granularity,
  type Overview,
  type ProductsOrder,
} from "@/lib/endpoints/analytics";
import { daysBetween, formatDate, formatMoney, formatNumber, formatPercent, toNumber } from "@/lib/format";
import { fill, lookup, t } from "@/lib/messages";
import { useCurrentBusiness } from "@/lib/permissions";
import type { Currency } from "@/lib/types";
import { useQuery } from "@/lib/use-query";

const GRANULARITIES: Granularity[] = ["day", "week", "month"];
const ORDERS: ProductsOrder[] = ["revenue", "units", "gross_profit"];
const LIMITS = [10, 25, 50];

const selectClass =
  "rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm text-slate-900 outline-none focus:border-emerald-600";

function ExpensesBreakdown({ overview, currency }: { overview: Overview; currency: Currency }) {
  const items = overview.expenses_by_category
    .filter((item) => (toNumber(item.amount) ?? 0) > 0)
    .sort((a, b) => (toNumber(b.amount) ?? 0) - (toNumber(a.amount) ?? 0));
  if (items.length === 0) return <EmptyState>{t.dashboard.noExpensesInPeriod}</EmptyState>;
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <CategoryBars
        items={items.map((item) => ({
          label: lookup(t.expenseCategories, item.category) ?? item.category,
          value: toNumber(item.amount) ?? 0,
          sharePct: toNumber(item.share_pct),
        }))}
        currency={currency}
        ariaLabel={t.analytics.expensesTitle}
        seriesName={t.dashboard.expenses}
      />
      <table className="w-full self-start text-sm">
        <thead>
          <tr className="border-b border-slate-200 text-left text-xs uppercase tracking-wide text-slate-500">
            <th className="py-2 pr-3 font-medium">{t.analytics.category}</th>
            <th className="py-2 pr-3 text-right font-medium">{t.analytics.amount}</th>
            <th className="py-2 text-right font-medium">{t.analytics.share}</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {items.map((item) => (
            <tr key={item.category}>
              <td className="py-2 pr-3 text-slate-700">{lookup(t.expenseCategories, item.category) ?? item.category}</td>
              <td className="py-2 pr-3 text-right tabular-nums">{formatMoney(item.amount, currency)}</td>
              <td className="py-2 text-right tabular-nums">{formatPercent(item.share_pct)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Completeness({ overview }: { overview: Overview }) {
  const c = overview.data_completeness;
  const rows: [string, string][] = [
    [t.analytics.costCoverage, formatPercent(c.cost_coverage_pct)],
    [t.analytics.productsWithoutCost, formatNumber(c.products_without_cost, 0)],
    [t.analytics.soldProductsWithoutCost, formatNumber(c.sold_products_without_cost, 0)],
    [t.analytics.firstSale, formatDate(c.first_sale_date)],
    [t.analytics.lastSale, formatDate(c.last_sale_date)],
    [t.analytics.firstExpense, formatDate(c.first_expense_date)],
    [t.analytics.lastExpense, formatDate(c.last_expense_date)],
  ];
  return (
    <Card title={t.analytics.completenessTitle}>
      <dl className="grid grid-cols-1 gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
        {rows.map(([label, value]) => (
          <div key={label} className="flex justify-between gap-3 border-b border-slate-100 py-1">
            <dt className="text-slate-600">{label}</dt>
            <dd className="font-medium tabular-nums text-slate-900">{value}</dd>
          </div>
        ))}
      </dl>
      <div className="mt-4">
        {c.warnings.length === 0 ? (
          <p className="text-sm text-slate-500">{t.analytics.noWarnings}</p>
        ) : (
          <DataWarnings codes={c.warnings} />
        )}
      </div>
    </Card>
  );
}

export function AnalyticsView() {
  const { business } = useCurrentBusiness();
  const { period, setPeriod } = usePeriod();
  const days = daysBetween(period.date_from, period.date_to);
  const [chosenGranularity, setGranularity] = useState<Granularity | null>(null);
  // Изборът на потребителя важи, докато е в границите на API за периода.
  const granularity =
    chosenGranularity && days <= MAX_DAYS_FOR_GRANULARITY[chosenGranularity]
      ? chosenGranularity
      : granularityFor(period);
  const [orderBy, setOrderBy] = useState<ProductsOrder>("revenue");
  const [limit, setLimit] = useState(10);

  const id = business.id;
  const currency = business.currency;
  const key = `${id}|${period.date_from}|${period.date_to}`;

  const overview = useQuery(`${key}|overview`, (signal) => analyticsApi.overview(id, period, signal));
  const trend = useQuery(`${key}|${granularity}|sales`, (signal) =>
    analyticsApi.sales(id, period, granularity, signal),
  );
  const products = useQuery(`${key}|${orderBy}|${limit}|products`, (signal) =>
    analyticsApi.topProducts(id, period, limit, signal, orderBy),
  );
  const health = useQuery(`${key}|health`, (signal) => analyticsApi.healthScore(id, period, signal));

  return (
    <main className="space-y-6">
      <PageHeader
        title={t.analytics.title}
        description={t.analytics.intro}
        actions={<PeriodPicker period={period} onChange={setPeriod} />}
      />

      <QuerySection query={overview}>
        {(data) => <MetricsTable overview={data} currency={currency} />}
      </QuerySection>

      <Card
        title={t.analytics.trendTitle}
        actions={
          <div role="group" aria-label={t.analytics.granularity} className="flex gap-1">
            {GRANULARITIES.map((value) => {
              const allowed = days <= MAX_DAYS_FOR_GRANULARITY[value];
              return (
                <button
                  key={value}
                  type="button"
                  aria-pressed={granularity === value}
                  disabled={!allowed}
                  title={allowed ? undefined : t.analytics.granularityTooLong}
                  onClick={() => setGranularity(value)}
                  className={`rounded-lg border px-3 py-1 text-sm font-medium transition disabled:cursor-not-allowed disabled:opacity-40 ${
                    granularity === value
                      ? "border-emerald-700 bg-emerald-700 text-white"
                      : "border-slate-300 bg-white text-slate-700 hover:border-emerald-600"
                  }`}
                >
                  {t.analytics.granularityOptions[value]}
                </button>
              );
            })}
          </div>
        }
      >
        <QuerySection query={trend}>
          {(data) => (
            <div className="space-y-6">
              <TrendChart points={data.points} granularity={data.granularity} currency={currency} height={320} />
              {data.points.some((point) => point.sales_count > 0) && (
                <div>
                  <h3 className="mb-2 text-sm font-semibold text-slate-900">{t.analytics.salesCountTitle}</h3>
                  <CountBars
                    points={data.points.map((point) => ({
                      label: tickLabel(point.start, data.granularity),
                      period: periodLabel(point, data.granularity),
                      value: point.sales_count,
                    }))}
                    ariaLabel={t.analytics.salesCountTitle}
                    seriesName={t.analytics.salesCount}
                  />
                </div>
              )}
            </div>
          )}
        </QuerySection>
      </Card>

      <Card
        title={t.analytics.productsTitle}
        actions={
          <div className="flex flex-wrap items-center gap-3 text-sm text-slate-600">
            <label className="flex items-center gap-2">
              {t.analytics.orderBy}
              <select
                value={orderBy}
                onChange={(event) => setOrderBy(event.target.value as ProductsOrder)}
                className={selectClass}
              >
                {ORDERS.map((value) => (
                  <option key={value} value={value}>
                    {t.analytics.orderOptions[value]}
                  </option>
                ))}
              </select>
            </label>
            <label className="flex items-center gap-2">
              {t.analytics.limit}
              <select
                value={limit}
                onChange={(event) => setLimit(Number(event.target.value))}
                className={selectClass}
              >
                {LIMITS.map((value) => (
                  <option key={value} value={value}>
                    {value}
                  </option>
                ))}
              </select>
            </label>
          </div>
        }
      >
        <QuerySection query={products}>
          {(data) =>
            data.results.length === 0 ? (
              <EmptyState>{t.dashboard.noSalesInPeriod}</EmptyState>
            ) : (
              <>
                <ProductsTable data={data} currency={currency} />
                <p className="mt-2 text-xs text-slate-500">
                  {fill(t.analytics.productsSold, { count: data.products_sold })}
                </p>
              </>
            )
          }
        </QuerySection>
      </Card>

      <Card title={t.analytics.expensesTitle}>
        <QuerySection query={overview}>
          {(data) => <ExpensesBreakdown overview={data} currency={currency} />}
        </QuerySection>
      </Card>

      <div className="grid gap-6 lg:grid-cols-5">
        <div className="lg:col-span-3">
          <QuerySection query={health}>{(data) => <HealthBreakdown health={data} />}</QuerySection>
        </div>
        <div className="lg:col-span-2">
          <QuerySection query={overview}>{(data) => <Completeness overview={data} />}</QuerySection>
        </div>
      </div>
    </main>
  );
}
