"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { AiPeriodSelect, lastDaysPeriod, type AiPeriodDays } from "@/components/ai/ai-period-select";
import { Pagination } from "@/components/dialog";
import { QuerySection } from "@/components/query-section";
import { RecommendationCard } from "@/components/recommendations/recommendation-card";
import { ActionButton, Card, EmptyState, FormError, Notice, PageHeader, Warning } from "@/components/ui";
import { aiErrorMessage } from "@/lib/ai-errors";
import {
  RECOMMENDATION_CATEGORIES,
  RECOMMENDATION_PRIORITIES,
  RECOMMENDATION_STATUSES,
  recommendationsApi,
  type Recommendation,
} from "@/lib/endpoints/recommendations";
import { fill, lookup, t } from "@/lib/messages";
import { useCurrentBusiness } from "@/lib/permissions";
import { useQuery } from "@/lib/use-query";

const PAGE_SIZE = 10;
/** По подразбиране — всички без остарелите (superseded). */
const ACTIVE = "active";
const ACTIVE_STATUSES = "new,accepted,rejected,done";
const ALL = "all";

const selectClass =
  "mt-0.5 block rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm text-slate-900 outline-none focus:border-emerald-600";

function useFilters() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const pick = (name: string, allowed: readonly string[], fallback: string) => {
    const value = params.get(name) ?? fallback;
    return allowed.includes(value) ? value : fallback;
  };
  const status = pick("status", [ACTIVE, ALL, ...RECOMMENDATION_STATUSES], ACTIVE);
  const priority = pick("priority", ["", ...RECOMMENDATION_PRIORITIES], "");
  const category = pick("category", ["", ...RECOMMENDATION_CATEGORIES], "");
  const page = Math.max(1, Number.parseInt(params.get("page") ?? "1", 10) || 1);

  function set(next: Partial<{ status: string; priority: string; category: string; page: number }>) {
    const query = new URLSearchParams(params.toString());
    for (const [key, value] of Object.entries(next)) {
      if (value === "" || value === undefined || (key === "page" && value === 1) || (key === "status" && value === ACTIVE)) {
        query.delete(key);
      } else {
        query.set(key, String(value));
      }
    }
    // Нов филтър — от първата страница.
    if (!("page" in next)) query.delete("page");
    const search = query.toString();
    router.replace(search ? `${pathname}?${search}` : pathname, { scroll: false });
  }

  return { status, priority, category, page, set };
}

export function RecommendationsView() {
  const { business, canEdit } = useCurrentBusiness();
  const id = business.id;
  const filters = useFilters();
  const [days, setDays] = useState<AiPeriodDays>(30);
  const [generating, setGenerating] = useState(false);
  const [generateError, setGenerateError] = useState<string | null>(null);
  const [generateNotice, setGenerateNotice] = useState<string | null>(null);
  const [overrides, setOverrides] = useState<Record<number, Recommendation>>({});

  const statusQuery = filters.status === ACTIVE ? ACTIVE_STATUSES : filters.status === ALL ? "" : filters.status;
  const filtered = filters.status !== ACTIVE || filters.priority !== "" || filters.category !== "";
  const list = useQuery(
    `${id}|recommendations|${statusQuery}|${filters.priority}|${filters.category}|${filters.page}`,
    (signal) =>
      recommendationsApi.list(
        id,
        {
          status: statusQuery,
          priority: filters.priority as Recommendation["priority"] | "",
          category: filters.category as Recommendation["category"] | "",
          page: filters.page,
          page_size: PAGE_SIZE,
        },
        signal,
      ),
  );

  async function generate() {
    setGenerating(true);
    setGenerateError(null);
    setGenerateNotice(null);
    try {
      const result = await recommendationsApi.generate(id, lastDaysPeriod(days));
      if (result.status === "no_signals") setGenerateNotice(t.recommendations.noSignals);
      else if (result.recommendations.length === 0) setGenerateNotice(t.recommendations.generatedNone);
      else setGenerateNotice(fill(t.recommendations.generated, { count: result.recommendations.length }));
      setOverrides({});
      filters.set({ page: 1 });
      list.reload();
    } catch (error) {
      setGenerateError(aiErrorMessage(error));
    } finally {
      setGenerating(false);
    }
  }

  return (
    <main className="space-y-6">
      <PageHeader title={t.recommendations.title} description={t.recommendations.intro} />

      <Card>
        {canEdit ? (
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-slate-600">{t.recommendations.supersedeNote}</p>
            <div className="flex flex-wrap items-center gap-3">
              <AiPeriodSelect
                value={days}
                onChange={setDays}
                disabled={generating}
                label={t.recommendations.generatePeriod}
              />
              <ActionButton onClick={generate} loading={generating}>
                {generating ? t.recommendations.generating : t.recommendations.generate}
              </ActionButton>
            </div>
          </div>
        ) : (
          <Warning>{t.recommendations.viewerNote}</Warning>
        )}
        <div className="mt-3 space-y-2 empty:mt-0">
          <FormError message={generateError} />
          {generateNotice && <Notice>{generateNotice}</Notice>}
        </div>
      </Card>

      <div className="flex flex-wrap items-end gap-3">
        <label className="text-sm text-slate-600">
          {t.recommendations.filterStatus}
          <select value={filters.status} onChange={(event) => filters.set({ status: event.target.value })} className={selectClass}>
            <option value={ACTIVE}>{t.recommendations.allActive}</option>
            {RECOMMENDATION_STATUSES.map((status) => (
              <option key={status} value={status}>
                {lookup(t.recommendations.statuses, status)}
              </option>
            ))}
            <option value={ALL}>{t.data.all}</option>
          </select>
        </label>
        <label className="text-sm text-slate-600">
          {t.recommendations.filterPriority}
          <select value={filters.priority} onChange={(event) => filters.set({ priority: event.target.value })} className={selectClass}>
            <option value="">{t.data.all}</option>
            {RECOMMENDATION_PRIORITIES.map((priority) => (
              <option key={priority} value={priority}>
                {lookup(t.recommendations.priorityShort, priority)}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm text-slate-600">
          {t.recommendations.filterCategory}
          <select value={filters.category} onChange={(event) => filters.set({ category: event.target.value })} className={selectClass}>
            <option value="">{t.data.all}</option>
            {RECOMMENDATION_CATEGORIES.map((category) => (
              <option key={category} value={category}>
                {lookup(t.recommendations.categories, category)}
              </option>
            ))}
          </select>
        </label>
        {filtered && (
          <ActionButton variant="ghost" size="sm" onClick={() => filters.set({ status: ACTIVE, priority: "", category: "" })}>
            {t.data.clearFilters}
          </ActionButton>
        )}
      </div>

      <QuerySection query={list}>
        {(data) =>
          data.results.length === 0 ? (
            <EmptyState>{filtered ? t.recommendations.emptyFiltered : t.recommendations.empty}</EmptyState>
          ) : (
            <>
              <p className="text-sm text-slate-500">{fill(t.data.total, { count: data.count })}</p>
              <div className="space-y-4">
                {data.results.map((item) => {
                  const current = overrides[item.id] ?? item;
                  return (
                    <RecommendationCard
                      key={`${item.id}-${item.updated_at}`}
                      item={current}
                      businessId={id}
                      currency={business.currency}
                      canEdit={canEdit}
                      onChange={(updated) => setOverrides((map) => ({ ...map, [updated.id]: updated }))}
                    />
                  );
                })}
              </div>
              <Pagination page={filters.page} count={data.count} pageSize={PAGE_SIZE} onPage={(page) => filters.set({ page })} />
            </>
          )
        }
      </QuerySection>
    </main>
  );
}
