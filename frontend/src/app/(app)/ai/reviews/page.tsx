"use client";

import { useState } from "react";

import { AiPeriodSelect, lastDaysPeriod, type AiPeriodDays } from "@/components/ai/ai-period-select";
import { ReviewAnalysisView } from "@/components/ai/review-analysis-view";
import { Pagination } from "@/components/dialog";
import { QuerySection } from "@/components/query-section";
import { ActionButton, Badge, Card, FormError, Notice, Warning } from "@/components/ui";
import { aiErrorMessage } from "@/lib/ai-errors";
import { reviewAnalysisApi, REVIEW_ANALYSIS_DEFAULT_DAYS, type ReviewAnalysis } from "@/lib/endpoints/review-analysis";
import { formatDate, formatDateTime } from "@/lib/format";
import { fill, t } from "@/lib/messages";
import { useCurrentBusiness } from "@/lib/permissions";
import { useQuery } from "@/lib/use-query";

const PAGE_SIZE = 10;

function HistoryItem({
  item,
  selected,
  onSelect,
}: {
  item: ReviewAnalysis;
  selected: boolean;
  onSelect: () => void;
}) {
  return (
    <li>
      <button
        type="button"
        onClick={onSelect}
        aria-current={selected ? "true" : undefined}
        className={`w-full rounded-lg px-3 py-2 text-left text-sm transition ${
          selected ? "bg-emerald-50 text-emerald-900" : "text-slate-700 hover:bg-slate-100"
        }`}
      >
        <span className="block font-medium">
          {item.period
            ? fill(t.ai.periodRange, { from: formatDate(item.period.date_from), to: formatDate(item.period.date_to) })
            : "—"}
        </span>
        <span className="flex items-center gap-1.5 text-xs text-slate-500">
          {formatDateTime(item.created_at)}
          {item.status !== "success" && <Badge tone="red">{t.ai.failed}</Badge>}
        </span>
      </button>
    </li>
  );
}

export default function ReviewAnalysisPage() {
  const { business, canEdit } = useCurrentBusiness();
  const id = business.id;
  const [days, setDays] = useState<AiPeriodDays>(REVIEW_ANALYSIS_DEFAULT_DAYS);
  const [page, setPage] = useState(1);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [running, setRunning] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const history = useQuery(`${id}|review-analyses|${page}`, (signal) => reviewAnalysisApi.list(id, page, signal));
  const firstId = history.data?.results[0]?.id ?? null;
  const activeId = selectedId ?? firstId;
  const detail = useQuery(activeId === null ? null : `${id}|review-analysis|${activeId}`, (signal) =>
    reviewAnalysisApi.get(id, activeId as number, signal),
  );

  async function run() {
    setRunning(true);
    setRunError(null);
    setNotice(null);
    try {
      const analysis = await reviewAnalysisApi.create(id, lastDaysPeriod(days));
      setPage(1);
      setSelectedId(analysis.id);
      setNotice(t.reviewAnalysis.created);
      history.reload();
    } catch (error) {
      setRunError(aiErrorMessage(error));
      // Неуспешният опит се пази в историята.
      history.reload();
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="space-y-6">
      <Card>
        {canEdit ? (
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-slate-600">{t.reviewAnalysis.hint}</p>
            <div className="flex flex-wrap items-center gap-3">
              <AiPeriodSelect value={days} onChange={setDays} disabled={running} />
              <ActionButton onClick={run} loading={running}>
                {running ? t.reviewAnalysis.running : t.reviewAnalysis.run}
              </ActionButton>
            </div>
          </div>
        ) : (
          <Warning>{t.ai.viewerOnly}</Warning>
        )}
        <div className="mt-3 space-y-2 empty:mt-0">
          <FormError message={runError} />
          {notice && <Notice>{notice}</Notice>}
        </div>
      </Card>

      <div className="grid gap-6 lg:grid-cols-4">
        <aside className="lg:col-span-1">
          <Card title={t.reviewAnalysis.historyTitle}>
            <QuerySection query={history}>
              {(data) =>
                data.results.length === 0 ? (
                  <p className="text-sm text-slate-500">{t.reviewAnalysis.noAnalyses}</p>
                ) : (
                  <>
                    <ul className="space-y-1">
                      {data.results.map((item) => (
                        <HistoryItem
                          key={item.id}
                          item={item}
                          selected={item.id === activeId}
                          onSelect={() => setSelectedId(item.id)}
                        />
                      ))}
                    </ul>
                    <Pagination page={page} count={data.count} pageSize={PAGE_SIZE} onPage={setPage} />
                  </>
                )
              }
            </QuerySection>
          </Card>
        </aside>
        <section className="lg:col-span-3">
          {activeId !== null && (
            <QuerySection query={detail}>
              {(data) => <ReviewAnalysisView key={data.id} analysis={data} businessId={id} />}
            </QuerySection>
          )}
        </section>
      </div>
    </div>
  );
}
