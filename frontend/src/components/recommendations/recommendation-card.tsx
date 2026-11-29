"use client";

/** Една препоръка: стъпки, ефект, доказателства (реалните стойности) и смяна на статуса. */
import { useState } from "react";

import { MetricValues } from "@/components/ai/insights";
import { ActionButton, Badge, FormError, inputClass, Notice } from "@/components/ui";
import {
  MAX_COMMENT_LENGTH,
  recommendationsApi,
  STATUS_TRANSITIONS,
  type Recommendation,
  type RecommendationSignal,
  type RecommendationStatus,
} from "@/lib/endpoints/recommendations";
import { errorMessage } from "@/lib/errors";
import { formatDate, formatDateTime, formatMoney, formatNumber, formatPercent } from "@/lib/format";
import { fill, lookup, t } from "@/lib/messages";
import type { Currency } from "@/lib/types";

const PRIORITY_TONE = { high: "red", medium: "amber", low: "neutral" } as const;
const STATUS_TONE = {
  new: "blue",
  accepted: "green",
  rejected: "neutral",
  done: "green",
  superseded: "neutral",
} as const satisfies Record<RecommendationStatus, string>;

const ACTION_LABEL: Record<RecommendationStatus, string> = {
  new: "",
  accepted: t.recommendations.accept,
  rejected: t.recommendations.reject,
  done: t.recommendations.markDone,
  superseded: "",
};

interface ProductDetail {
  name: string;
  price: string | null;
  unit_cost: string | null;
  gross_margin_pct: string | null;
  target_price: string | null;
}

interface ComplaintDetail {
  title: string;
  severity: string;
  mention_count: number | null;
}

function SignalDetails({ signal, currency }: { signal: RecommendationSignal; currency: Currency }) {
  const products = Array.isArray(signal.details.products) ? (signal.details.products as ProductDetail[]) : [];
  const complaints = Array.isArray(signal.details.complaints)
    ? (signal.details.complaints as ComplaintDetail[])
    : [];
  return (
    <li className="rounded-lg bg-slate-50 px-3 py-2">
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="text-sm font-medium text-slate-800">
          {lookup(t.recommendations.signalNames, signal.id) ?? signal.id}
        </span>
        <Badge tone={PRIORITY_TONE[signal.severity]}>
          {lookup(t.recommendations.priorityShort, signal.severity) ?? signal.severity}
        </Badge>
      </div>
      {products.length > 0 && (
        <table className="mt-2 w-full text-xs">
          <thead>
            <tr className="text-left text-slate-500">
              <th className="py-1 pr-2 font-medium">{t.pricing.product}</th>
              <th className="py-1 pr-2 text-right font-medium">{t.pricing.price}</th>
              <th className="py-1 pr-2 text-right font-medium">{t.pricing.unitCost}</th>
              <th className="py-1 pr-2 text-right font-medium">{t.pricing.margin}</th>
              <th className="py-1 text-right font-medium">{t.pricing.targetPrice}</th>
            </tr>
          </thead>
          <tbody>
            {products.map((product) => (
              <tr key={product.name}>
                <td className="py-1 pr-2 text-slate-700">{product.name}</td>
                <td className="py-1 pr-2 text-right tabular-nums">{formatMoney(product.price, currency)}</td>
                <td className="py-1 pr-2 text-right tabular-nums">{formatMoney(product.unit_cost, currency)}</td>
                <td className="py-1 pr-2 text-right tabular-nums">{formatPercent(product.gross_margin_pct)}</td>
                <td className="py-1 text-right tabular-nums">{formatMoney(product.target_price, currency)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {complaints.length > 0 && (
        <ul className="mt-2 space-y-0.5 text-xs text-slate-700">
          {complaints.map((complaint) => (
            <li key={complaint.title}>
              {complaint.title} · {lookup(t.reviewAnalysis.severity, complaint.severity) ?? complaint.severity}
              {complaint.mention_count !== null &&
                ` · ${fill(t.reviewAnalysis.mentions, { count: formatNumber(complaint.mention_count, 0) })}`}
            </li>
          ))}
        </ul>
      )}
    </li>
  );
}

export function RecommendationCard({
  item,
  businessId,
  currency,
  canEdit,
  onChange,
}: {
  item: Recommendation;
  businessId: number;
  currency: Currency;
  canEdit: boolean;
  onChange: (updated: Recommendation) => void;
}) {
  const [showEvidence, setShowEvidence] = useState(false);
  const [comment, setComment] = useState(item.status_comment);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const transitions = STATUS_TRANSITIONS[item.status];
  const superseded = item.status === "superseded";
  const metricKeys = Object.keys(item.evidence.metrics ?? {});
  const signals = item.evidence.signals ?? [];

  async function update(input: { status?: RecommendationStatus; status_comment?: string }, key: string) {
    setBusy(key);
    setError(null);
    setNotice(null);
    try {
      const updated = await recommendationsApi.update(businessId, item.id, input);
      onChange(updated);
      setNotice(input.status ? t.recommendations.statusChanged : t.recommendations.commentSaved);
    } catch (err) {
      setError(errorMessage(err) || t.common.unexpectedError);
    } finally {
      setBusy(null);
    }
  }

  return (
    <article
      className={`rounded-2xl border bg-white p-5 shadow-sm ${superseded ? "border-slate-200 opacity-70" : "border-slate-200"}`}
    >
      <div className="mb-2 flex flex-wrap items-center gap-1.5">
        <Badge tone={PRIORITY_TONE[item.priority]}>{lookup(t.recommendations.priority, item.priority)}</Badge>
        <Badge>{lookup(t.recommendations.categories, item.category) ?? item.category}</Badge>
        <Badge tone={STATUS_TONE[item.status]}>{lookup(t.recommendations.statuses, item.status)}</Badge>
        {item.is_hypothesis && <Badge tone="blue">{t.recommendations.hypothesis}</Badge>}
        <Badge>{lookup(t.ai.confidence, item.confidence) ?? item.confidence}</Badge>
      </div>
      <h2 className="text-base font-semibold text-slate-900">{item.title}</h2>
      <p className="mt-1 whitespace-pre-wrap text-sm text-slate-700">{item.explanation}</p>

      {item.action_steps.length > 0 && (
        <>
          <h3 className="mt-3 text-sm font-semibold text-slate-900">{t.recommendations.steps}</h3>
          <ol className="mt-1 list-decimal space-y-0.5 pl-5 text-sm text-slate-700">
            {item.action_steps.map((step) => (
              <li key={step}>{step}</li>
            ))}
          </ol>
        </>
      )}
      {item.expected_impact && (
        <p className="mt-3 text-sm text-slate-700">
          <span className="font-semibold text-slate-900">{t.recommendations.expectedImpact}: </span>
          {item.expected_impact}
        </p>
      )}

      {(metricKeys.length > 0 || signals.length > 0) && (
        <div className="mt-3">
          <button
            type="button"
            aria-expanded={showEvidence}
            onClick={() => setShowEvidence((value) => !value)}
            className="text-sm font-medium text-emerald-700 hover:underline"
          >
            {showEvidence ? t.recommendations.hideEvidence : t.recommendations.showEvidence}
          </button>
          {showEvidence && (
            <div className="mt-2 space-y-3">
              <MetricValues keys={metricKeys} metrics={item.evidence.metrics} currency={currency} />
              {signals.length > 0 && (
                <div>
                  <p className="text-xs font-medium text-slate-500">{t.recommendations.signals}</p>
                  <ul className="mt-1 space-y-1.5">
                    {signals.map((signal) => (
                      <SignalDetails key={signal.id} signal={signal} currency={currency} />
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      <p className="mt-3 text-xs text-slate-500">
        {fill(t.recommendations.period, { from: formatDate(item.period_start), to: formatDate(item.period_end) })} ·{" "}
        {fill(t.recommendations.createdAt, { date: formatDateTime(item.created_at) })}
        {item.status_changed_at &&
          ` · ${fill(t.recommendations.changedAt, { date: formatDateTime(item.status_changed_at) })}`}
      </p>
      {!canEdit && item.status_comment && (
        <p className="mt-2 rounded-lg bg-slate-50 px-3 py-2 text-sm text-slate-700">
          <span className="font-medium">{t.recommendations.comment}: </span>
          {item.status_comment}
        </p>
      )}

      {canEdit && !superseded && (
        <div className="mt-4 space-y-2 border-t border-slate-100 pt-4">
          <FormError message={error} />
          {notice && <Notice>{notice}</Notice>}
          <label htmlFor={`comment-${item.id}`} className="block text-xs font-medium text-slate-600">
            {t.recommendations.comment}
          </label>
          <textarea
            id={`comment-${item.id}`}
            rows={2}
            maxLength={MAX_COMMENT_LENGTH}
            value={comment}
            onChange={(event) => setComment(event.target.value)}
            placeholder={t.recommendations.commentPlaceholder}
            className={`${inputClass} text-sm`}
          />
          <div className="flex flex-wrap gap-2">
            {transitions.map((status) => (
              <ActionButton
                key={status}
                size="sm"
                variant={status === "rejected" ? "secondary" : "primary"}
                loading={busy === status}
                disabled={busy !== null}
                onClick={() => update({ status, status_comment: comment }, status)}
              >
                {ACTION_LABEL[status]}
              </ActionButton>
            ))}
            <ActionButton
              size="sm"
              variant="ghost"
              loading={busy === "comment"}
              disabled={busy !== null || comment === item.status_comment}
              onClick={() => update({ status_comment: comment }, "comment")}
            >
              {t.recommendations.saveComment}
            </ActionButton>
          </div>
        </div>
      )}
    </article>
  );
}
