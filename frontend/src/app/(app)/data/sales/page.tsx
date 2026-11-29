"use client";

import { useState } from "react";

import {
  DateRangeFilter,
  formText,
  SelectFilter,
  SOURCE_OPTIONS,
  type DateRange,
} from "@/components/data/filters";
import { ResourceManager, type Column } from "@/components/data/resource-manager";
import { Field, FieldMessages, inputClass, Spinner, Warning } from "@/components/ui";
import type { FieldErrors } from "@/lib/api";
import {
  MAX_PAGE_SIZE,
  productsApi,
  salesApi,
  type Product,
  type Sale,
  type SaleInput,
} from "@/lib/endpoints/data";
import { formatDateTime, formatMoney, formatNumber, nowLocalInput, toLocalInput } from "@/lib/format";
import { fill, t } from "@/lib/messages";
import { useCurrentBusiness } from "@/lib/permissions";
import type { Currency } from "@/lib/types";
import { useQuery } from "@/lib/use-query";

interface SaleFilters extends DateRange {
  product: string;
  source: string;
}

function SaleFormFields({
  sale,
  errors,
  products,
  loading,
  currency,
}: {
  sale: Sale | null;
  errors: FieldErrors;
  products: Product[];
  loading: boolean;
  currency: Currency;
}) {
  const [productId, setProductId] = useState(sale ? String(sale.product) : "");
  const selected = products.find((p) => String(p.id) === productId);
  // При добавяне се предлагат само активните продукти; при редакция — и текущият.
  const options = products.filter((p) => p.is_active || p.id === sale?.product);

  if (loading && products.length === 0) return <Spinner label={t.common.loading} />;
  if (options.length === 0) return <Warning>{t.sales.noProducts}</Warning>;

  return (
    <>
      <div>
        <label htmlFor="product" className="mb-1 block text-sm font-medium text-slate-700">
          {t.sales.product}
        </label>
        <select
          id="product"
          name="product"
          value={productId}
          onChange={(event) => setProductId(event.target.value)}
          aria-invalid={errors.product?.length ? true : undefined}
          className={inputClass}
          required
        >
          <option value="">{t.sales.chooseProduct}</option>
          {options.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name} — {formatMoney(p.selling_price, currency)}
              {p.is_active ? "" : ` (${t.products.inactive})`}
            </option>
          ))}
        </select>
        <FieldMessages errors={errors.product} />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field
          label={t.sales.quantity}
          name="quantity"
          type="number"
          inputMode="decimal"
          min="0"
          step="0.001"
          defaultValue={sale?.quantity ?? "1"}
          required
          errors={errors.quantity}
        />
        <Field
          label={`${t.sales.unitPrice} (${currency})`}
          name="unit_price"
          type="number"
          inputMode="decimal"
          min="0"
          step="0.01"
          defaultValue={sale?.unit_price}
          optional={!sale}
          hint={
            !sale && selected
              ? fill(t.sales.unitPriceHint, { price: formatMoney(selected.selling_price, currency) })
              : undefined
          }
          errors={errors.unit_price}
        />
      </div>
      <Field
        label={t.sales.soldAt}
        name="sold_at"
        type="datetime-local"
        defaultValue={sale ? toLocalInput(sale.sold_at) : nowLocalInput()}
        required
        errors={errors.sold_at}
      />
    </>
  );
}

export default function SalesPage() {
  const { business } = useCurrentBusiness();
  const currency = business.currency;
  const products = useQuery(`${business.id}|products-all`, (signal) =>
    productsApi.list(business.id, { page_size: MAX_PAGE_SIZE }, signal),
  );
  const productList = products.data?.results ?? [];

  const columns: Column<Sale>[] = [
    { header: t.sales.soldAt, cell: (s) => formatDateTime(s.sold_at) },
    { header: t.sales.product, cell: (s) => <span className="font-medium">{s.product_name}</span> },
    { header: t.sales.quantity, align: "right", cell: (s) => formatNumber(s.quantity, 3) },
    { header: t.sales.unitPrice, align: "right", cell: (s) => formatMoney(s.unit_price, currency) },
    {
      header: t.sales.total,
      align: "right",
      cell: (s) => <span className="font-medium">{formatMoney(s.total_amount, currency)}</span>,
    },
    { header: t.data.source, cell: (s) => t.sources[s.source] ?? s.source },
  ];

  return (
    <ResourceManager<Sale, SaleInput, SaleFilters>
      api={salesApi}
      columns={columns}
      addTitle={t.sales.addTitle}
      editTitle={t.sales.editTitle}
      describe={(s) => `${s.product_name}, ${formatDateTime(s.sold_at)}`}
      filters={{
        initial: { date_from: "", date_to: "", product: "", source: "" },
        toQuery: (f) => ({ ...f }),
        render: (f, set) => (
          <>
            <DateRangeFilter filters={f} setFilters={set} />
            <SelectFilter
              label={t.sales.product}
              value={f.product}
              onChange={(product) => set({ ...f, product })}
              options={productList.map((p) => ({ value: String(p.id), label: p.name }))}
            />
            <SelectFilter
              label={t.data.source}
              value={f.source}
              onChange={(source) => set({ ...f, source })}
              options={SOURCE_OPTIONS}
            />
          </>
        ),
      }}
      parseForm={(form, sale) => {
        const unitPrice = formText(form, "unit_price");
        const product = formText(form, "product");
        return {
          product: product ? Number(product) : null,
          quantity: formText(form, "quantity"),
          // Празна цена при добавяне → цената на продукта (решава API).
          ...(unitPrice || sale ? { unit_price: unitPrice } : {}),
          sold_at: formText(form, "sold_at"),
        };
      }}
      renderForm={(sale, errors) => (
        <SaleFormFields
          sale={sale}
          errors={errors}
          products={productList}
          loading={products.loading}
          currency={currency}
        />
      )}
    />
  );
}
