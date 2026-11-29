/** Продуктите по приходи, бройки или брутна печалба (до 50). */
import { Badge } from "@/components/ui";
import type { TopProducts } from "@/lib/endpoints/analytics";
import { formatMoney, formatNumber, formatPercent } from "@/lib/format";
import { t } from "@/lib/messages";
import type { Currency } from "@/lib/types";

export function ProductsTable({ data, currency }: { data: TopProducts; currency: Currency }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-slate-200 text-left text-xs uppercase tracking-wide text-slate-500">
            <th className="py-2 pr-3 font-medium">{t.analytics.product}</th>
            <th className="py-2 pr-3 text-right font-medium">{t.analytics.revenue}</th>
            <th className="py-2 pr-3 text-right font-medium">{t.analytics.share}</th>
            <th className="py-2 pr-3 text-right font-medium">{t.analytics.units}</th>
            <th className="py-2 pr-3 text-right font-medium">{t.analytics.salesCount}</th>
            <th className="py-2 pr-3 text-right font-medium">{t.analytics.grossProfit}</th>
            <th className="py-2 text-right font-medium">{t.analytics.grossMargin}</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {data.results.map((product) => (
            <tr key={product.product_id}>
              <td className="py-2 pr-3">
                <span className="font-medium text-slate-800">{product.name}</span>{" "}
                {!product.has_cost && <Badge tone="amber">{t.analytics.noCostBadge}</Badge>}{" "}
                {!product.is_active && <Badge>{t.analytics.inactiveBadge}</Badge>}
              </td>
              <td className="py-2 pr-3 text-right tabular-nums">{formatMoney(product.revenue, currency)}</td>
              <td className="py-2 pr-3 text-right tabular-nums">{formatPercent(product.revenue_share_pct)}</td>
              <td className="py-2 pr-3 text-right tabular-nums">{formatNumber(product.units_sold, 3)}</td>
              <td className="py-2 pr-3 text-right tabular-nums">{formatNumber(product.sales_count, 0)}</td>
              <td className="py-2 pr-3 text-right tabular-nums">{formatMoney(product.gross_profit, currency)}</td>
              <td className="py-2 text-right tabular-nums">{formatPercent(product.gross_margin_pct)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
