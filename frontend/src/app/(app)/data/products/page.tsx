"use client";

import { formText, SelectFilter, TextFilter } from "@/components/data/filters";
import { isConflict, ResourceManager, type Column } from "@/components/data/resource-manager";
import { Badge, CheckboxField, Field, TextAreaField } from "@/components/ui";
import { productsApi, type Product, type ProductInput } from "@/lib/endpoints/data";
import { formatMoney } from "@/lib/format";
import { t } from "@/lib/messages";
import { useCurrentBusiness } from "@/lib/permissions";

interface ProductFilters {
  search: string;
  is_active: string;
}

const ACTIVE_OPTIONS = [
  { value: "true", label: t.products.active },
  { value: "false", label: t.products.inactive },
];

export default function ProductsPage() {
  const { business } = useCurrentBusiness();
  const currency = business.currency;

  const columns: Column<Product>[] = [
    {
      header: t.products.name,
      cell: (p) => (
        <span className="font-medium text-slate-900">
          {p.name}
          {p.description && (
            <span className="block max-w-xs truncate text-xs font-normal text-slate-500">
              {p.description}
            </span>
          )}
        </span>
      ),
    },
    { header: t.products.category, cell: (p) => p.category || "—" },
    { header: t.products.sellingPrice, align: "right", cell: (p) => formatMoney(p.selling_price, currency) },
    {
      header: t.products.unitCost,
      align: "right",
      cell: (p) =>
        p.unit_cost === null ? (
          <Badge tone="amber">{t.products.noCost}</Badge>
        ) : (
          formatMoney(p.unit_cost, currency)
        ),
    },
    {
      header: t.products.status,
      cell: (p) =>
        p.is_active ? (
          <Badge tone="green">{t.products.active}</Badge>
        ) : (
          <Badge>{t.products.inactive}</Badge>
        ),
    },
    { header: t.data.source, cell: (p) => t.sources[p.source] ?? p.source },
  ];

  return (
    <ResourceManager<Product, ProductInput, ProductFilters>
      api={productsApi}
      columns={columns}
      addTitle={t.products.addTitle}
      editTitle={t.products.editTitle}
      describe={(p) => p.name}
      deleteError={(error) => (isConflict(error) ? t.products.deleteBlocked : null)}
      filters={{
        initial: { search: "", is_active: "" },
        toQuery: (f) => ({ search: f.search.trim(), is_active: f.is_active }),
        render: (f, set) => (
          <>
            <TextFilter label={t.data.search} value={f.search} onChange={(search) => set({ ...f, search })} />
            <SelectFilter
              label={t.products.status}
              value={f.is_active}
              onChange={(is_active) => set({ ...f, is_active })}
              options={ACTIVE_OPTIONS}
            />
          </>
        ),
      }}
      parseForm={(form) => ({
        name: formText(form, "name"),
        category: formText(form, "category"),
        description: formText(form, "description"),
        selling_price: formText(form, "selling_price"),
        unit_cost: formText(form, "unit_cost") || null,
        is_active: form.get("is_active") === "on",
      })}
      renderForm={(p, errors) => (
        <>
          <Field label={t.products.name} name="name" defaultValue={p?.name} maxLength={200} required errors={errors.name} />
          <Field
            label={t.products.category}
            name="category"
            defaultValue={p?.category}
            maxLength={100}
            optional
            hint={t.products.categoryHint}
            errors={errors.category}
          />
          <div className="grid gap-4 sm:grid-cols-2">
            <Field
              label={`${t.products.sellingPrice} (${currency})`}
              name="selling_price"
              type="number"
              inputMode="decimal"
              min="0"
              step="0.01"
              defaultValue={p?.selling_price}
              required
              errors={errors.selling_price}
            />
            <Field
              label={`${t.products.unitCost} (${currency})`}
              name="unit_cost"
              type="number"
              inputMode="decimal"
              min="0"
              step="0.01"
              defaultValue={p?.unit_cost ?? ""}
              optional
              hint={t.products.unitCostHint}
              errors={errors.unit_cost}
            />
          </div>
          <TextAreaField
            label={t.products.description}
            name="description"
            defaultValue={p?.description}
            optional
            errors={errors.description}
          />
          <CheckboxField
            label={t.products.isActive}
            name="is_active"
            defaultChecked={p?.is_active ?? true}
            errors={errors.is_active}
          />
        </>
      )}
    />
  );
}
