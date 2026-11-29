"use client";

/** Резултат от анализ на отзиви: обобщение, статистика, положителни теми и оплаквания. */
import { useState } from "react";

import { DataGaps } from "@/components/ai/insights";
import { Badge, Card, Spinner } from "@/components/ui";
import { ApiError } from "@/lib/api";
import { reviewsApi, type Review } from "@/lib/endpoints/data";
import type { Complaint, ReviewAnalysis, ReviewTheme } from "@/lib/endpoints/review-analysis";
import { formatDate, formatNumber, toNumber } from "@/lib/format";
import { fill, lookup, t } from "@/lib/messages";
import { aiFailureText } from "@/lib/ai-errors";

const MAX_SHOWN_REVIEWS = 10;
const SEVERITY_RANK = { high: 0, medium: 1, low: 2 } as const;
const SEVERITY_TONE = { high: "red", medium: "amber", low: "neutral" } as const;

type Loaded = { id: number; review: Review | null };

function ThemeReviews({ businessId, ids }: { businessId: number; ids: number[] }) {
  const [state, setState] = useState<"closed" | "loading" | "open">("closed");
  const [items, setItems] = useState<Loaded[]>([]);
  const shown = ids.slice(0, MAX_SHOWN_REVIEWS);

  async function open() {
    if (state === "open") {
      setState("closed");
      return;
    }
    setState("loading");
    const loaded = await Promise.all(
      shown.map(async (id): Promise<Loaded> => {
        try {
          return { id, review: await reviewsApi.get(businessId, id) };
        } catch (error) {
          if (error instanceof ApiError && error.status === 404) return { id, review: null };
          throw error;
        }
      }),
    ).catch(() => null);
    setItems(loaded ?? []);
    setState("open");
  }

  return (
    <div className="mt-2">
      <button type="button" onClick={open} className="text-xs font-medium text-emerald-700 hover:underline">
        {state === "open" ? t.reviewAnalysis.hideReviews : t.reviewAnalysis.showReviews}
      </button>
      {state === "loading" && <Spinner label={t.common.loading} />}
      {state === "open" && (
        <ul className="mt-2 space-y-2">
          {items.length === 0 && <li className="text-xs text-red-600">{t.common.unexpectedError}</li>}
          {items.map(({ id, review }) => (
            <li key={id} className="rounded-lg bg-slate-50 px-3 py-2 text-sm">
              {review ? (
                <>
                  <p className="text-xs text-slate-500">
                    {"★".repeat(review.rating)}
                    {"☆".repeat(5 - review.rating)} · {formatDate(review.review_date)}
                  </p>
                  <p className="mt-0.5 whitespace-pre-wrap text-slate-700">{review.review_text || "—"}</p>
                </>
              ) : (
                <p className="text-xs text-slate-500">{t.reviewAnalysis.reviewMissing}</p>
              )}
            </li>
          ))}
          {ids.length > shown.length && (
            <li className="text-xs text-slate-500">
              {fill(t.reviewAnalysis.moreReviews, { shown: shown.length, total: ids.length })}
            </li>
          )}
        </ul>
      )}
    </div>
  );
}

function ThemeCard({
  theme,
  businessId,
  complaint,
}: {
  theme: ReviewTheme | Complaint;
  businessId: number;
  complaint?: Complaint;
}) {
  return (
    <li className="rounded-xl border border-slate-200 p-3">
      <div className="flex flex-wrap items-center gap-1.5">
        <p className="text-sm font-medium text-slate-900">{theme.title}</p>
        {complaint && (
          <Badge tone={SEVERITY_TONE[complaint.severity]}>
            {lookup(t.reviewAnalysis.severity, complaint.severity) ?? complaint.severity}
          </Badge>
        )}
        <Badge>{fill(t.reviewAnalysis.mentions, { count: theme.mention_count ?? theme.review_ids.length })}</Badge>
      </div>
      <p className="mt-1 text-sm text-slate-600">{theme.description}</p>
      {complaint && (
        <p className="mt-2 rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-900">
          <span className="font-medium">{t.reviewAnalysis.suggestedAction}: </span>
          {complaint.suggested_action}
        </p>
      )}
      <ThemeReviews businessId={businessId} ids={theme.review_ids} />
    </li>
  );
}

function Stats({ metrics }: { metrics: ReviewAnalysis["metrics"] }) {
  if (!metrics) return null;
  const total = toNumber(metrics.reviews_count) ?? 0;
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <dl className="space-y-1 text-sm">
        {(["reviews_count", "reviews_with_text", "reviews_analyzed"] as const).map((key) => (
          <div key={key} className="flex justify-between gap-3">
            <dt className="text-slate-600">{t.metrics[key]}</dt>
            <dd className="font-medium tabular-nums">{formatNumber(metrics[key] ?? null, 0)}</dd>
          </div>
        ))}
        <div className="flex justify-between gap-3">
          <dt className="text-slate-600">{t.metrics.average_rating}</dt>
          <dd className="font-medium tabular-nums">
            {metrics.average_rating == null ? "—" : `${formatNumber(metrics.average_rating, 2)} / 5`}
          </dd>
        </div>
      </dl>
      <ul className="space-y-1 text-xs text-slate-600" aria-label={t.reviewAnalysis.statsTitle}>
        {[5, 4, 3, 2, 1].map((stars) => {
          const count = toNumber(metrics[`rating_${stars}_count`]) ?? 0;
          const pct = total > 0 ? (count / total) * 100 : 0;
          return (
            <li key={stars} className="flex items-center gap-2">
              <span className="w-6">{stars} ★</span>
              <span className="h-2 flex-1 rounded-full bg-slate-100">
                <span className="block h-2 rounded-full bg-amber-400" style={{ width: `${pct}%` }} />
              </span>
              <span className="w-8 text-right tabular-nums">{count}</span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

export function ReviewAnalysisView({ analysis, businessId }: { analysis: ReviewAnalysis; businessId: number }) {
  const period = analysis.period;
  const title = period
    ? fill(t.ai.periodRange, { from: formatDate(period.date_from), to: formatDate(period.date_to) })
    : formatDate(analysis.created_at);

  if (analysis.status !== "success" || !analysis.result) {
    return (
      <Card title={title}>
        <p className="text-sm text-red-700">
          {t.ai.failed}: {aiFailureText(analysis.error_code)}
        </p>
      </Card>
    );
  }
  const result = analysis.result;
  const complaints = [...result.complaints].sort(
    (a, b) => SEVERITY_RANK[a.severity] - SEVERITY_RANK[b.severity],
  );

  return (
    <div className="space-y-6">
      <Card title={title}>
        <h3 className="text-sm font-semibold text-slate-900">{t.reviewAnalysis.summary}</h3>
        <p className="mt-1 whitespace-pre-wrap text-sm text-slate-700">{result.summary}</p>
        <DataGaps gaps={result.data_gaps} />
        <h3 className="mb-2 mt-5 text-sm font-semibold text-slate-900">{t.reviewAnalysis.statsTitle}</h3>
        <Stats metrics={analysis.metrics} />
      </Card>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title={t.reviewAnalysis.complaintsTitle}>
          {complaints.length === 0 ? (
            <p className="text-sm text-slate-500">{t.reviewAnalysis.noComplaints}</p>
          ) : (
            <ul className="space-y-3">
              {complaints.map((item, index) => (
                <ThemeCard key={`${item.title}-${index}`} theme={item} complaint={item} businessId={businessId} />
              ))}
            </ul>
          )}
        </Card>
        <Card title={t.reviewAnalysis.positiveTitle}>
          {result.positive_themes.length === 0 ? (
            <p className="text-sm text-slate-500">{t.reviewAnalysis.noPositive}</p>
          ) : (
            <ul className="space-y-3">
              {result.positive_themes.map((item, index) => (
                <ThemeCard key={`${item.title}-${index}`} theme={item} businessId={businessId} />
              ))}
            </ul>
          )}
        </Card>
      </div>
    </div>
  );
}
