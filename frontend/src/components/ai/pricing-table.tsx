/** Таблица на ценовия асистент: единична икономика и цена за целевия марж. */
import { ActionButton, Badge } from "@/components/ui";
import type { PricingItem, PricingStatus } from "@/lib/endpoints/pricing";
import { formatMoney, formatNumber, formatPercent } from "@/lib/format";
import { lookup, t } from "@/lib/messages";
import type { Currency } from "@/lib/types";

const STATUS_TONE = {
  below_cost: "red",
  below_target: "amber",
  on_target: "green",
  zero_price: "red",
  no_cost: "neutral",
} as const satisfies Record<PricingStatus, string>;

export function PricingStatusBadge({ status }: { status: PricingStatus }) {
  return <Badge tone={STATUS_TONE[status]}>{lookup(t.pricing.statuses, status) ?? status}</Badge>;
}

export function PricingTable({
  items,
  currency,
  onSimulate,
}: {
  items: PricingItem[];
  currency: Currency;
  onSimulate: (productId: number) => void;
}) {
  const money = (value: string | null) => formatMoney(value, currency);
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-slate-200 text-left text-xs uppercase tracking-wide text-slate-500">
            <th className="py-2 pr-3 font-medium">{t.pricing.product}</th>
            <th className="py-2 pr-3 text-right font-medium">{t.pricing.price}</th>
            <th className="py-2 pr-3 text-right font-medium">{t.pricing.unitCost}</th>
            <th className="py-2 pr-3 text-right font-medium">{t.pricing.unitProfit}</th>
            <th className="py-2 pr-3 text-right font-medium">{t.pricing.margin}</th>
            <th className="py-2 pr-3 text-right font-medium">{t.pricing.markup}</th>
            <th className="py-2 pr-3 text-right font-medium">{t.pricing.targetPrice}</th>
            <th className="py-2 pr-3 text-right font-medium">{t.pricing.unitsSold}</th>
            <th className="py-2 pr-3 font-medium">{t.pricing.status}</th>
            <th className="py-2 font-medium">
              <span className="sr-only">{t.common.actions}</span>
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {items.map((item) => (
            <tr key={item.product_id}>
              <td className="py-2 pr-3">
                <span className="font-medium text-slate-800">{item.name}</span>
                {!item.is_active && (
                  <span className="ml-1.5">
                    <Badge>{t.analytics.inactiveBadge}</Badge>
                  </span>
                )}
                {item.category && <span className="block text-xs text-slate-500">{item.category}</span>}
              </td>
              <td className="py-2 pr-3 text-right tabular-nums">{money(item.price)}</td>
              <td className="py-2 pr-3 text-right tabular-nums">{money(item.unit_cost)}</td>
              <td className="py-2 pr-3 text-right tabular-nums">{money(item.unit_profit)}</td>
              <td className="py-2 pr-3 text-right tabular-nums">{formatPercent(item.gross_margin_pct)}</td>
              <td className="py-2 pr-3 text-right tabular-nums">{formatPercent(item.markup_pct)}</td>
              <td className="py-2 pr-3 text-right tabular-nums">{money(item.target_price)}</td>
              <td className="py-2 pr-3 text-right tabular-nums">{formatNumber(item.history.units_sold, 3)}</td>
              <td className="py-2 pr-3">
                <PricingStatusBadge status={item.status} />
              </td>
              <td className="py-2 text-right">
                <ActionButton size="sm" variant="ghost" onClick={() => onSimulate(item.product_id)}>
                  {t.pricing.simulate}
                </ActionButton>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
