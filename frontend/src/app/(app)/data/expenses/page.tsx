"use client";

import {
  DateRangeFilter,
  formText,
  SelectFilter,
  SOURCE_OPTIONS,
  type DateRange,
} from "@/components/data/filters";
import { ResourceManager, type Column } from "@/components/data/resource-manager";
import { Field, SelectField, TextAreaField } from "@/components/ui";
import {
  EXPENSE_CATEGORIES,
  expensesApi,
  type Expense,
  type ExpenseCategory,
  type ExpenseInput,
} from "@/lib/endpoints/data";
import { formatDate, formatMoney, today } from "@/lib/format";
import { t } from "@/lib/messages";
import { useCurrentBusiness } from "@/lib/permissions";

interface ExpenseFilters extends DateRange {
  category: string;
  source: string;
}

const CATEGORY_OPTIONS = EXPENSE_CATEGORIES.map((value) => ({
  value,
  label: t.expenseCategories[value] ?? value,
}));

export default function ExpensesPage() {
  const { business } = useCurrentBusiness();
  const currency = business.currency;

  const columns: Column<Expense>[] = [
    { header: t.expenses.date, cell: (e) => formatDate(e.expense_date) },
    {
      header: t.expenses.category,
      cell: (e) => <span className="font-medium">{t.expenseCategories[e.category] ?? e.category}</span>,
    },
    {
      header: t.expenses.description,
      cell: (e) => <span className="block max-w-sm truncate">{e.description || "—"}</span>,
    },
    {
      header: t.expenses.amount,
      align: "right",
      cell: (e) => <span className="font-medium">{formatMoney(e.amount, currency)}</span>,
    },
    { header: t.data.source, cell: (e) => t.sources[e.source] ?? e.source },
  ];

  return (
    <ResourceManager<Expense, ExpenseInput, ExpenseFilters>
      api={expensesApi}
      columns={columns}
      addTitle={t.expenses.addTitle}
      editTitle={t.expenses.editTitle}
      describe={(e) =>
        `${t.expenseCategories[e.category] ?? e.category}, ${formatMoney(e.amount, currency)}, ${formatDate(e.expense_date)}`
      }
      filters={{
        initial: { date_from: "", date_to: "", category: "", source: "" },
        toQuery: (f) => ({ ...f }),
        render: (f, set) => (
          <>
            <DateRangeFilter filters={f} setFilters={set} />
            <SelectFilter
              label={t.expenses.category}
              value={f.category}
              onChange={(category) => set({ ...f, category })}
              options={CATEGORY_OPTIONS}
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
      parseForm={(form) => ({
        category: formText(form, "category") as ExpenseCategory,
        amount: formText(form, "amount"),
        expense_date: formText(form, "expense_date"),
        description: formText(form, "description"),
      })}
      renderForm={(e, errors) => (
        <>
          <SelectField
            label={t.expenses.category}
            name="category"
            defaultValue={e?.category ?? "other"}
            errors={errors.category}
          >
            {CATEGORY_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </SelectField>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field
              label={`${t.expenses.amount} (${currency})`}
              name="amount"
              type="number"
              inputMode="decimal"
              min="0"
              step="0.01"
              defaultValue={e?.amount}
              required
              errors={errors.amount}
            />
            <Field
              label={t.expenses.date}
              name="expense_date"
              type="date"
              defaultValue={e?.expense_date ?? today()}
              required
              errors={errors.expense_date}
            />
          </div>
          <TextAreaField
            label={t.expenses.description}
            name="description"
            defaultValue={e?.description}
            optional
            errors={errors.description}
          />
        </>
      )}
    />
  );
}
