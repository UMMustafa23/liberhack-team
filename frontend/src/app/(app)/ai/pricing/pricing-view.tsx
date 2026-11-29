"use client";

import { useRef, useState, type FormEvent } from "react";

import { PriceSimulator } from "@/components/ai/price-simulator";
import { PricingStatusBadge, PricingTable } from "@/components/ai/pricing-table";
import { PeriodPicker, usePeriod } from "@/components/period-picker";
import { QuerySection } from "@/components/query-section";
import { ActionButton, Card, CheckboxField, EmptyState, FormError, inputClass, Warning } from "@/components/ui";
import {
  DEFAULT_TARGET_MARGIN,
  PRICING_STATUSES,
  pricingApi,
  type PricingOrder,
} from "@/lib/endpoints/pricing";
import { lookup, t } from "@/lib/messages";
import { useCurrentBusiness } from "@/lib/permissions";
import { useQuery } from "@/lib/use-query";
import { toNumber } from "@/lib/format";

const ORDERS: PricingOrder[] = ["margin", "name", "units"];

export function PricingView() {
  const { business } = useCurrentBusiness();
  const id = business.id;
  const { period, setPeriod } = usePeriod();
  const [targetMargin, setTargetMargin] = useState(DEFAULT_TARGET_MARGIN);
  const [targetError, setTargetError] = useState<string | null>(null);
  const [includeInactive, setIncludeInactive] = useState(false);
  const [orderBy, setOrderBy] = useState<PricingOrder>("margin");
  const [productId, setProductId] = useState<number | null>(null);
  const simulatorRef = useRef<HTMLDivElement>(null);

  const query = { ...period, target_margin_pct: targetMargin, include_inactive: includeInactive, order_by: orderBy };
  const overview = useQuery(
    `${id}|pricing|${period.date_from}|${period.date_to}|${targetMargin}|${includeInactive}|${orderBy}`,
    (signal) => pricingApi.overview(id, query, signal),
  );

  function onTargetSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const raw = String(new FormData(event.currentTarget).get("target") ?? "").trim();
    const value = toNumber(raw);
    if (value === null || value < 0 || value >= 100) {
      setTargetError(t.pricing.targetMargin + ": 0–99,99");
      return;
    }
    setTargetError(null);
    setTargetMargin(String(Math.round(value * 100) / 100));
  }

  function simulate(productIdToSimulate: number) {
    setProductId(productIdToSimulate);
    simulatorRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <form onSubmit={onTargetSubmit} noValidate className="flex flex-wrap items-end gap-3">
          <label className="text-sm text-slate-600">
            {t.pricing.targetMargin}
            <input
              name="target"
              type="number"
              inputMode="decimal"
              min="0"
              max="99.99"
              step="0.01"
              defaultValue={targetMargin}
              className={`${inputClass} mt-0.5 w-28 py-1.5 text-sm`}
            />
          </label>
          <ActionButton type="submit" variant="secondary">
            {t.period.apply}
          </ActionButton>
          <label className="text-sm text-slate-600">
            {t.pricing.orderBy}
            <select
              value={orderBy}
              onChange={(event) => setOrderBy(event.target.value as PricingOrder)}
              className={`${inputClass} mt-0.5 py-1.5 text-sm`}
            >
              {ORDERS.map((value) => (
                <option key={value} value={value}>
                  {t.pricing.orderOptions[value]}
                </option>
              ))}
            </select>
          </label>
          <div className="pb-2">
            <CheckboxField
              label={t.pricing.includeInactive}
              name="include_inactive"
              checked={includeInactive}
              onChange={(event) => setIncludeInactive(event.target.checked)}
            />
          </div>
        </form>
        <PeriodPicker period={period} onChange={setPeriod} />
      </div>
      <FormError message={targetError} />

      <QuerySection query={overview}>
        {(data) => (
          <div className="space-y-6">
            <Card title={t.pricing.tableTitle}>
              {data.results.length === 0 ? (
                <EmptyState>{t.pricing.noProducts}</EmptyState>
              ) : (
                <>
                  <div className="mb-3 flex flex-wrap gap-2 text-xs">
                    {PRICING_STATUSES.filter((status) => data.summary.by_status[status] > 0).map((status) => (
                      <span key={status} className="flex items-center gap-1">
                        <PricingStatusBadge status={status} /> {data.summary.by_status[status]}
                      </span>
                    ))}
                  </div>
                  <PricingTable items={data.results} currency={business.currency} onSimulate={simulate} />
                </>
              )}
              {data.warnings.length > 0 && (
                <div className="mt-3">
                  <Warning>
                    <ul className="list-disc space-y-0.5 pl-5">
                      {data.warnings.map((code) => (
                        <li key={code}>{lookup(t.pricing.warnings, code) ?? code}</li>
                      ))}
                    </ul>
                  </Warning>
                </div>
              )}
            </Card>
            <div ref={simulatorRef} className="scroll-mt-4">
              <PriceSimulator
                key={`${productId ?? "none"}`}
                businessId={id}
                currency={business.currency}
                products={data.results}
                productId={productId}
                onProductChange={setProductId}
                period={period}
                targetMargin={targetMargin}
              />
            </div>
          </div>
        )}
      </QuerySection>
    </div>
  );
}
