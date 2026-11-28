"use client";

import type { ReactNode } from "react";

import { CategoryBars } from "@/components/charts/category-bars";
import { TrendChart } from "@/components/charts/trend-chart";
import { HealthScoreCard } from "@/components/dashboard/health-score-card";
import { KpiCard } from "@/components/dashboard/kpi-card";
import { DataWarnings, RecommendationsPreview, TopProductsCard } from "@/components/dashboard/panels";
import { PeriodPicker, usePeriod } from "@/components/period-picker";
import { ButtonLink, Card, EmptyState, LoadError, PageHeader, Spinner } from "@/components/ui";
import {
  analyticsApi,
  type Granularity,
  type Overview,
  type PeriodQuery,
} from "@/lib/endpoints/analytics";
import { recommendationsApi } from "@/lib/endpoints/recommendations";
import { errorMessage } from "@/lib/errors";
import { daysBetween, formatMoney, formatNumber, formatPercent, toNumber } from "@/lib/format";
import { t } from "@/lib/messages";
import { useCurrentBusiness } from "@/lib/permissions";
import type { Currency } from "@/lib/types";
import { useQuery, type QueryResult } from "@/lib/use-query";

const TOP_PRODUCTS = 5;
const RECOMMENDATIONS = 3;

/** Дни до месец, седмици до половин година, иначе месеци (в границите на API). */
function granularityFor(period: PeriodQuery): Granularity {
  const days = daysBetween(period.date_from, period.date_to);
  if (days <= 31) return "day";
  if (days <= 186) return "week";
  return "month";
}

function Section<T>({
  query,
  children,
}: {
  query: QueryResult<T>;
  children: (data: T) => ReactNode;
}) {
  if (query.error !== undefined) {
    return (
      <LoadError
        message={errorMessage(query.error) || t.common.unexpectedError}
        onRetry={query.reload}
        retryLabel={t.common.retry}
      />
    );
  }
  if (!query.data) return <Spinner label={t.common.loading} />;
  return <div className={query.loading ? "opacity-60 transition" : "transition"}>{children(query.data)}</div>;
}

function Kpis({ overview, currency }: { overview: Overview; currency: Currency }) {
  const m = overview.metrics;
  const money = (value: string | number | null) => formatMoney(value, currency);
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-3 xl:grid-cols-6">
      <KpiCard label={t.dashboard.revenue} metric={m.revenue} format={money} />
      <KpiCard label={t.dashboard.expenses} metric={m.expenses_total} format={money} higherIsBetter={false} />
      <KpiCard label={t.dashboard.netProfit} metric={m.net_profit} format={money} />
      <KpiCard
        label={t.dashboard.netMargin}
        metric={m.net_margin_pct}
        format={(value) => formatPercent(value)}
        percentPoints
      />
      <KpiCard
        label={t.dashboard.salesCount}
        metric={m.sales_count}
        format={(value) => formatNumber(value, 0)}
      />
      <KpiCard label={t.dashboard.averageSale} metric={m.average_sale_value} format={money} />
    </div>
  );
}

function ExpensesCard({ overview, currency }: { overview: Overview; currency: Currency }) {
  const items = overview.expenses_by_category
    .map((item) => ({
      label: t.expenseCategories[item.category] ?? item.category,
      value: toNumber(item.amount) ?? 0,
      sharePct: toNumber(item.share_pct),
    }))
    .filter((item) => item.value > 0)
    .sort((a, b) => b.value - a.value);
  return (
    <Card title={t.dashboard.expensesTitle}>
      {items.length === 0 ? (
        <EmptyState>{t.dashboard.noExpensesInPeriod}</EmptyState>
      ) : (
        <CategoryBars
          items={items}
          currency={currency}
          ariaLabel={t.dashboard.expensesTitle}
          seriesName={t.dashboard.expenses}
        />
      )}
    </Card>
  );
}

function NoDataYet({ canEdit }: { canEdit: boolean }) {
  return (
    <Card>
      <h2 className="text-lg font-semibold text-slate-900">{t.dashboard.emptyTitle}</h2>
      <p className="mt-1 max-w-2xl text-sm text-slate-600">
        {canEdit ? t.dashboard.emptyText : t.dashboard.emptyViewerText}
      </p>
      {canEdit && (
        <div className="mt-4 flex flex-wrap gap-2">
          <ButtonLink href="/data/imports/new">{t.dashboard.goToImport}</ButtonLink>
          <ButtonLink href="/data/products" variant="secondary">
            {t.dashboard.goToData}
          </ButtonLink>
        </div>
      )}
    </Card>
  );
}

export function DashboardView() {
  const { business, canEdit } = useCurrentBusiness();
  const { period, setPeriod } = usePeriod();
  const granularity = granularityFor(period);
  const key = `${business.id}|${period.date_from}|${period.date_to}`;
  const id = business.id;

  const overview = useQuery(`${key}|overview`, (signal) => analyticsApi.overview(id, period, signal));
  const trend = useQuery(`${key}|${granularity}|sales`, (signal) =>
    analyticsApi.sales(id, period, granularity, signal),
  );
  const health = useQuery(`${key}|health`, (signal) => analyticsApi.healthScore(id, period, signal));
  const products = useQuery(`${key}|products`, (signal) =>
    analyticsApi.topProducts(id, period, TOP_PRODUCTS, signal),
  );
  const recommendations = useQuery(`${id}|recommendations`, (signal) =>
    recommendationsApi.list(id, { status: "new", page_size: RECOMMENDATIONS }, signal),
  );

  const completeness = overview.data?.data_completeness;
  // Бизнесът изобщо няма продажби и разходи (не само в избрания период).
  const noDataAtAll = completeness ? !completeness.first_sale_date && !completeness.first_expense_date : false;
  const currency = business.currency;

  return (
    <main className="space-y-6">
      <PageHeader
        title={t.dashboard.title}
        description={`${business.name} · ${t.categories[business.category]}`}
        actions={<PeriodPicker period={period} onChange={setPeriod} />}
      />

      {noDataAtAll && <NoDataYet canEdit={canEdit} />}

      <Section query={overview}>
        {(data) => (
          <div className="space-y-3">
            <Kpis overview={data} currency={currency} />
            {!noDataAtAll && <DataWarnings codes={data.data_completeness.warnings} />}
          </div>
        )}
      </Section>

      {noDataAtAll ? (
        <div className="grid gap-6 lg:grid-cols-2">
          <Section query={health}>{(data) => <HealthScoreCard health={data} />}</Section>
          <Section query={recommendations}>{(data) => <RecommendationsPreview items={data.results} />}</Section>
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="space-y-6 lg:col-span-2">
            <Card title={t.dashboard.trendTitle}>
              <Section query={trend}>
                {(data) => (
                  <TrendChart points={data.points} granularity={data.granularity} currency={currency} />
                )}
              </Section>
            </Card>
            <div className="grid gap-6 md:grid-cols-2">
              <Section query={products}>{(data) => <TopProductsCard data={data} currency={currency} />}</Section>
              <Section query={overview}>{(data) => <ExpensesCard overview={data} currency={currency} />}</Section>
            </div>
          </div>
          <div className="space-y-6">
            <Section query={health}>{(data) => <HealthScoreCard health={data} />}</Section>
            <Section query={recommendations}>{(data) => <RecommendationsPreview items={data.results} />}</Section>
          </div>
        </div>
      )}
    </main>
  );
}
