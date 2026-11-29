/** Части на AI отговорите: изводи с използваните показатели и липсващите данни. */
import { Badge } from "@/components/ui";
import type { Insight, MetricValue } from "@/lib/endpoints/ai";
import { formatMetric, metricLabel } from "@/lib/metric-labels";
import { lookup, t } from "@/lib/messages";
import type { Currency } from "@/lib/types";

/** Реалните стойности на показателите (от входа на модела, не от неговия текст). */
export function MetricValues({
  keys,
  metrics,
  currency,
}: {
  keys: string[];
  metrics: Record<string, MetricValue> | null | undefined;
  currency: Currency;
}) {
  if (keys.length === 0) return null;
  return (
    <dl className="mt-2 flex flex-wrap gap-1.5 text-xs">
      {keys.map((key) => (
        <div key={key} className="rounded-md bg-slate-100 px-2 py-0.5 text-slate-600">
          <dt className="inline">{metricLabel(key)}: </dt>
          <dd className="inline font-medium tabular-nums text-slate-900">
            {formatMetric(key, metrics?.[key], currency)}
          </dd>
        </div>
      ))}
    </dl>
  );
}

export function InsightList({
  insights,
  metrics,
  currency,
}: {
  insights: Insight[];
  metrics: Record<string, MetricValue> | null | undefined;
  currency: Currency;
}) {
  if (insights.length === 0) return null;
  return (
    <ul className="mt-3 space-y-2">
      {insights.map((insight, index) => (
        <li key={`${insight.title}-${index}`} className="rounded-xl border border-slate-200 bg-white p-3">
          <div className="flex flex-wrap items-center gap-1.5">
            <p className="text-sm font-medium text-slate-900">{insight.title}</p>
            {insight.is_hypothesis && <Badge tone="blue">{t.ai.hypothesis}</Badge>}
            <Badge>{lookup(t.ai.confidence, insight.confidence) ?? insight.confidence}</Badge>
          </div>
          <p className="mt-1 text-sm text-slate-600">{insight.explanation}</p>
          <MetricValues keys={insight.metric_keys} metrics={metrics} currency={currency} />
        </li>
      ))}
    </ul>
  );
}

export function DataGaps({ gaps }: { gaps: string[] }) {
  if (gaps.length === 0) return null;
  return (
    <div className="mt-3 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">
      <p className="font-medium">{t.ai.dataGaps}</p>
      <ul className="mt-1 list-disc space-y-0.5 pl-5">
        {gaps.map((gap) => (
          <li key={gap}>{gap}</li>
        ))}
      </ul>
    </div>
  );
}
