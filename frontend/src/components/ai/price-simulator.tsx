"use client";

/** Симулатор на цена: само изчисление на сървъра, цената на продукта не се променя. */
import { useState, type FormEvent } from "react";

import { CompareBars } from "@/components/charts/compare-bars";
import { ActionButton, Badge, Card, Field, FormError, SelectField, Warning } from "@/components/ui";
import type { PeriodQuery } from "@/lib/endpoints/analytics";
import { pricingApi, type PriceSimulation, type PricingItem } from "@/lib/endpoints/pricing";
import { errorMessage, fieldErrorsOf } from "@/lib/errors";
import { formatMoney, formatNumber, formatPercent, formatSigned, toNumber } from "@/lib/format";
import { fill, lookup, t } from "@/lib/messages";
import type { Currency } from "@/lib/types";

import { PricingStatusBadge } from "./pricing-table";

function Result({ result, currency }: { result: PriceSimulation; currency: Currency }) {
  const money = (value: string | null) => formatMoney(value, currency);
  const rows: { label: string; now: string; next: string; change: string }[] = [
    {
      label: t.pricing.price,
      now: money(result.current.price),
      next: money(result.simulated.price),
      change: `${formatSigned(result.change.price_change, currency, 2)} (${formatSigned(result.change.price_change_pct, "%")})`,
    },
    {
      label: t.pricing.unitCost,
      now: money(result.current.unit_cost),
      next: money(result.simulated.unit_cost),
      change: result.cost_source ? lookup(t.pricing.costSource, result.cost_source) ?? "" : "—",
    },
    {
      label: t.pricing.unitProfit,
      now: money(result.current.unit_profit),
      next: money(result.simulated.unit_profit),
      change: formatSigned(result.change.unit_profit_change, currency, 2),
    },
    {
      label: t.pricing.margin,
      now: formatPercent(result.current.gross_margin_pct),
      next: formatPercent(result.simulated.gross_margin_pct),
      change: formatSigned(result.change.gross_margin_change, t.dashboard.percentPoints),
    },
    {
      label: t.pricing.markup,
      now: formatPercent(result.current.markup_pct),
      next: formatPercent(result.simulated.markup_pct),
      change: "",
    },
  ];
  const impact = result.impact;
  const warnings = result.warnings.map((code) => lookup(t.pricing.warnings, code)).filter(Boolean);

  return (
    <div className="mt-5 space-y-5">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="font-medium text-slate-900">{result.product.name}</span>
        <PricingStatusBadge status={result.simulated.status} />
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-slate-200 text-left text-xs uppercase tracking-wide text-slate-500">
              <th className="py-2 pr-3 font-medium" />
              <th className="py-2 pr-3 text-right font-medium">{t.pricing.now}</th>
              <th className="py-2 pr-3 text-right font-medium">{t.pricing.simulated}</th>
              <th className="py-2 text-right font-medium">{t.pricing.changeCol}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows.map((row) => (
              <tr key={row.label}>
                <td className="py-2 pr-3 text-slate-700">{row.label}</td>
                <td className="py-2 pr-3 text-right tabular-nums">{row.now}</td>
                <td className="py-2 pr-3 text-right font-medium tabular-nums">{row.next}</td>
                <td className="py-2 text-right tabular-nums text-slate-600">{row.change}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {impact && (
        <div>
          <h3 className="mb-2 text-sm font-semibold text-slate-900">
            {t.pricing.impactTitle} · {formatNumber(impact.units_sold, 3)} {t.dashboard.units}
          </h3>
          <CompareBars
            rows={[
              {
                label: t.pricing.revenue,
                before: toNumber(impact.revenue_current),
                after: toNumber(impact.revenue_simulated),
              },
              {
                label: t.pricing.grossProfit,
                before: toNumber(impact.gross_profit_current),
                after: toNumber(impact.gross_profit_simulated),
              },
            ]}
            currency={currency}
            beforeName={t.pricing.now}
            afterName={t.pricing.simulated}
            ariaLabel={t.pricing.chartTitle}
          />
          <dl className="mt-3 grid gap-2 text-sm sm:grid-cols-2">
            <div className="flex justify-between gap-3">
              <dt className="text-slate-600">{t.pricing.revenue}</dt>
              <dd className="tabular-nums">{formatSigned(impact.revenue_change, currency, 2)}</dd>
            </div>
            <div className="flex justify-between gap-3">
              <dt className="text-slate-600">{t.pricing.grossProfit}</dt>
              <dd className="tabular-nums">
                {formatSigned(impact.gross_profit_change, currency, 2)}
                {impact.gross_profit_change_pct !== null && ` (${formatSigned(impact.gross_profit_change_pct, "%")})`}
              </dd>
            </div>
            <div className="flex justify-between gap-3 sm:col-span-2">
              <dt className="text-slate-600">{t.pricing.breakEven}</dt>
              <dd className="tabular-nums">
                {formatNumber(impact.break_even_units, 3)}
                {impact.break_even_volume_change_pct !== null &&
                  ` · ${fill(t.pricing.breakEvenChange, { pct: formatSigned(impact.break_even_volume_change_pct, "%") })}`}
              </dd>
            </div>
          </dl>
        </div>
      )}

      {warnings.length > 0 && (
        <Warning>
          <ul className="list-disc space-y-0.5 pl-5">
            {warnings.map((text) => (
              <li key={text}>{text}</li>
            ))}
          </ul>
        </Warning>
      )}
    </div>
  );
}

export function PriceSimulator({
  businessId,
  currency,
  products,
  productId,
  onProductChange,
  period,
  targetMargin,
}: {
  businessId: number;
  currency: Currency;
  products: PricingItem[];
  productId: number | null;
  onProductChange: (id: number | null) => void;
  period: PeriodQuery;
  targetMargin: string;
}) {
  const product = products.find((item) => item.product_id === productId) ?? null;
  // Компонентът се създава наново при смяна на продукта (key) — началната цена е целевата.
  const [newPrice, setNewPrice] = useState(product?.target_price ?? product?.price ?? "");
  const [cost, setCost] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [localError, setLocalError] = useState<string | null>(null);
  const [result, setResult] = useState<PriceSimulation | null>(null);

  function selectProduct(id: number | null) {
    onProductChange(id);
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!product) {
      setLocalError(t.pricing.pickFromTable);
      return;
    }
    const price = toNumber(newPrice);
    if (price === null || price < 0) {
      setLocalError(t.pricing.priceRequired);
      return;
    }
    setLocalError(null);
    setBusy(true);
    setError(null);
    try {
      setResult(
        await pricingApi.simulate(businessId, {
          product_id: product.product_id,
          new_price: newPrice,
          unit_cost: cost.trim() === "" ? null : cost,
          target_margin_pct: targetMargin,
          ...period,
        }),
      );
    } catch (err) {
      setError(err);
      setResult(null);
    } finally {
      setBusy(false);
    }
  }

  const fields = fieldErrorsOf(error);

  return (
    <Card title={t.pricing.simulatorTitle}>
      <p className="mb-4 text-sm text-slate-600">{t.pricing.simulatorIntro}</p>
      <form onSubmit={onSubmit} noValidate className="space-y-4">
        <FormError message={localError ?? (error ? errorMessage(error) || null : null)} />
        <SelectField
          label={t.pricing.product}
          name="sim-product"
          value={productId ?? ""}
          onChange={(event) => selectProduct(event.target.value ? Number(event.target.value) : null)}
          errors={fields.product_id}
        >
          <option value="">{t.pricing.chooseProduct}</option>
          {products.map((item) => (
            <option key={item.product_id} value={item.product_id}>
              {item.name}
            </option>
          ))}
        </SelectField>
        {product && (
          <p className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
            {t.pricing.price}: {formatMoney(product.price, currency)} · {t.pricing.unitCost}:{" "}
            {formatMoney(product.unit_cost, currency)} · <PricingStatusBadge status={product.status} />
          </p>
        )}
        <div className="grid gap-4 sm:grid-cols-2">
          <Field
            label={`${t.pricing.newPrice} (${currency})`}
            name="sim-new-price"
            type="number"
            inputMode="decimal"
            min="0"
            step="0.01"
            value={newPrice}
            onChange={(event) => setNewPrice(event.target.value)}
            errors={fields.new_price}
          />
          <Field
            label={`${t.pricing.costOverride} (${currency})`}
            name="sim-cost"
            type="number"
            inputMode="decimal"
            min="0"
            step="0.01"
            value={cost}
            onChange={(event) => setCost(event.target.value)}
            optional
            hint={t.pricing.costOverrideHint}
            errors={fields.unit_cost}
          />
        </div>
        <div className="flex flex-wrap gap-2">
          <ActionButton type="submit" loading={busy}>
            {busy ? t.pricing.simulating : t.pricing.simulate}
          </ActionButton>
          {product?.target_price && (
            <ActionButton variant="secondary" onClick={() => setNewPrice(product.target_price ?? "")}>
              {t.pricing.useTarget} ({formatMoney(product.target_price, currency)})
            </ActionButton>
          )}
          {product && !product.has_cost && <Badge tone="amber">{t.pricing.statuses.no_cost}</Badge>}
        </div>
      </form>
      {result && <Result result={result} currency={currency} />}
    </Card>
  );
}
