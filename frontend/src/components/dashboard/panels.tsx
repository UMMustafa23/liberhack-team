/** По-малките блокове на таблото: топ продукти, препоръки, предупреждения за данните. */
import Link from "next/link";

import { Badge, Card, EmptyState, Warning } from "@/components/ui";
import type { TopProducts } from "@/lib/endpoints/analytics";
import type { Recommendation } from "@/lib/endpoints/recommendations";
import { formatMoney, formatNumber, formatPercent, toNumber } from "@/lib/format";
import { t } from "@/lib/messages";
import type { Currency } from "@/lib/types";

export function TopProductsCard({ data, currency }: { data: TopProducts; currency: Currency }) {
  return (
    <Card title={t.dashboard.topProductsTitle}>
      {data.results.length === 0 ? (
        <EmptyState>{t.dashboard.noSalesInPeriod}</EmptyState>
      ) : (
        <ol className="space-y-3">
          {data.results.map((product) => {
            const share = toNumber(product.revenue_share_pct) ?? 0;
            return (
              <li key={product.product_id}>
                <div className="flex items-baseline justify-between gap-3 text-sm">
                  <span className="truncate font-medium text-slate-800">{product.name}</span>
                  <span className="whitespace-nowrap tabular-nums text-slate-900">
                    {formatMoney(product.revenue, currency)}
                  </span>
                </div>
                <div className="mt-1 h-1.5 rounded-full bg-slate-100" aria-hidden>
                  <div className="h-1.5 rounded-full bg-emerald-600" style={{ width: `${share}%` }} />
                </div>
                <p className="mt-0.5 text-xs text-slate-500">
                  {formatPercent(product.revenue_share_pct)} {t.dashboard.share} ·{" "}
                  {formatNumber(product.units_sold, 3)} {t.dashboard.units}
                </p>
              </li>
            );
          })}
        </ol>
      )}
    </Card>
  );
}

const PRIORITY_TONE = { high: "red", medium: "amber", low: "neutral" } as const;

export function RecommendationsPreview({ items }: { items: Recommendation[] }) {
  return (
    <Card
      title={t.dashboard.recommendationsTitle}
      actions={
        <Link href="/recommendations" className="text-sm font-medium text-emerald-700 hover:underline">
          {t.recommendations.viewAll}
        </Link>
      }
    >
      {items.length === 0 ? (
        <p className="text-sm text-slate-500">{t.dashboard.noRecommendations}</p>
      ) : (
        <ul className="space-y-3">
          {items.map((item) => (
            <li key={item.id} className="rounded-xl border border-slate-100 p-3">
              <div className="mb-1 flex flex-wrap gap-1.5">
                <Badge tone={PRIORITY_TONE[item.priority]}>
                  {t.recommendations.priority[item.priority]}
                </Badge>
                <Badge>{t.recommendations.categories[item.category] ?? item.category}</Badge>
                {item.is_hypothesis && <Badge tone="blue">{t.recommendations.hypothesis}</Badge>}
              </div>
              <p className="text-sm font-medium text-slate-900">{item.title}</p>
              <p className="mt-0.5 line-clamp-2 text-sm text-slate-600">{item.explanation}</p>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

export function DataWarnings({ codes }: { codes: string[] }) {
  const known = codes.filter((code) => t.overviewWarnings[code]);
  if (known.length === 0) return null;
  return (
    <Warning>
      <p className="font-medium">{t.dashboard.warningsTitle}</p>
      <ul className="mt-1 list-disc space-y-0.5 pl-5">
        {known.map((code) => (
          <li key={code}>{t.overviewWarnings[code]}</li>
        ))}
      </ul>
    </Warning>
  );
}
