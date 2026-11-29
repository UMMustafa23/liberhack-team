"use client";

/**
 * Общ списък с CRUD за данните на бизнеса: таблица, филтри, пагинация,
 * форма за добавяне/редакция в модален прозорец и потвърждение за изтриване.
 * Валидацията е в API — грешките по полета се показват под самите полета.
 */
import { useState, type FormEvent, type ReactNode } from "react";

import { ConfirmDialog, Dialog, Pagination } from "@/components/dialog";
import { ActionButton, EmptyState, FormError, LoadError, Notice, Spinner } from "@/components/ui";
import { ApiError, type FieldErrors, type Query } from "@/lib/api";
import type { ResourceApi } from "@/lib/endpoints/data";
import { errorMessage, fieldErrorsOf } from "@/lib/errors";
import { fill, t } from "@/lib/messages";
import { useCurrentBusiness } from "@/lib/permissions";
import { useQuery } from "@/lib/use-query";

const PAGE_SIZE = 20;

export interface Column<T> {
  header: string;
  cell: (row: T) => ReactNode;
  align?: "right";
}

export interface FilterConfig<F> {
  initial: F;
  toQuery: (filters: F) => Query;
  render: (filters: F, setFilters: (filters: F) => void) => ReactNode;
}

interface ResourceManagerProps<T extends { id: number }, Input, F> {
  api: ResourceApi<T, Input>;
  columns: Column<T>[];
  filters: FilterConfig<F>;
  addTitle: string;
  editTitle: string;
  /** Полетата на формата; record = null при добавяне. */
  renderForm: (record: T | null, errors: FieldErrors) => ReactNode;
  parseForm: (form: FormData, record: T | null) => Input;
  /** Кратко име на записа за потвърждението при изтриване. */
  describe: (row: T) => string;
  /** Съобщение при неуспешно изтриване (напр. 409 за продукт с продажби). */
  deleteError?: (error: unknown) => string | null;
}

type Editing<T> = { record: T | null } | null;

export function ResourceManager<T extends { id: number }, Input, F>({
  api,
  columns,
  filters: filterConfig,
  addTitle,
  editTitle,
  renderForm,
  parseForm,
  describe,
  deleteError,
}: ResourceManagerProps<T, Input, F>) {
  const { business, canEdit } = useCurrentBusiness();
  const [filters, setFiltersState] = useState<F>(filterConfig.initial);
  const [page, setPage] = useState(1);
  const [notice, setNotice] = useState<string | null>(null);

  const [editing, setEditing] = useState<Editing<T>>(null);
  const [formError, setFormError] = useState<unknown>(null);
  const [saving, setSaving] = useState(false);

  const [deleting, setDeleting] = useState<T | null>(null);
  const [deleteBusy, setDeleteBusy] = useState(false);
  const [deleteMessage, setDeleteMessage] = useState<string | null>(null);

  const query = { ...filterConfig.toQuery(filters), page, page_size: PAGE_SIZE };
  const list = useQuery(`${business.id}|${JSON.stringify(query)}`, (signal) =>
    api.list(business.id, query, signal),
  );

  const filtered = Object.values(filterConfig.toQuery(filters)).some(
    (value) => value !== null && value !== undefined && value !== "",
  );

  function setFilters(next: F) {
    setFiltersState(next);
    setPage(1);
    setNotice(null);
  }

  function openForm(record: T | null) {
    setNotice(null);
    setFormError(null);
    setEditing({ record });
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!editing) return;
    const record = editing.record;
    const input = parseForm(new FormData(event.currentTarget), record);
    setSaving(true);
    setFormError(null);
    try {
      if (record) await api.update(business.id, record.id, input);
      else await api.create(business.id, input);
      setEditing(null);
      setNotice(record ? t.data.saved : t.data.created);
      list.reload();
    } catch (error) {
      setFormError(error);
    } finally {
      setSaving(false);
    }
  }

  async function onDelete() {
    if (!deleting) return;
    setDeleteBusy(true);
    setDeleteMessage(null);
    try {
      await api.remove(business.id, deleting.id);
      setDeleting(null);
      setNotice(t.data.deleted);
      // Последният запис на страницата → към предишната страница.
      if (list.data && list.data.results.length === 1 && page > 1) setPage(page - 1);
      else list.reload();
    } catch (error) {
      const custom = deleteError?.(error);
      setDeleteMessage(custom ?? (errorMessage(error) || t.common.unexpectedError));
    } finally {
      setDeleteBusy(false);
    }
  }

  const data = list.data;
  const formMessage = formError ? errorMessage(formError) : null;

  return (
    <div className="space-y-4">
      {!canEdit && <Notice>{t.data.readOnly}</Notice>}

      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="flex flex-wrap items-end gap-3">{filterConfig.render(filters, setFilters)}</div>
        <div className="flex items-center gap-2">
          {filtered && (
            <ActionButton variant="ghost" size="sm" onClick={() => setFilters(filterConfig.initial)}>
              {t.data.clearFilters}
            </ActionButton>
          )}
          {canEdit && <ActionButton onClick={() => openForm(null)}>{t.data.add}</ActionButton>}
        </div>
      </div>

      {notice && <Notice>{notice}</Notice>}

      {list.error !== undefined && (
        <LoadError
          message={errorMessage(list.error) || t.common.unexpectedError}
          onRetry={list.reload}
          retryLabel={t.common.retry}
        />
      )}

      {!data && list.loading && <Spinner label={t.common.loading} />}

      {data && (
        <div className={list.loading ? "opacity-60 transition" : "transition"}>
          <p className="mb-2 text-sm text-slate-500">{fill(t.data.total, { count: data.count })}</p>
          {data.results.length === 0 ? (
            <EmptyState>{filtered ? t.data.emptyFiltered : t.data.empty}</EmptyState>
          ) : (
            <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white shadow-sm">
              <table className="min-w-full divide-y divide-slate-200 text-sm">
                <thead className="bg-slate-50">
                  <tr>
                    {columns.map((column) => (
                      <th
                        key={column.header}
                        scope="col"
                        className={`px-4 py-2.5 font-medium text-slate-600 ${
                          column.align === "right" ? "text-right" : "text-left"
                        }`}
                      >
                        {column.header}
                      </th>
                    ))}
                    {canEdit && (
                      <th scope="col" className="px-4 py-2.5 text-right font-medium text-slate-600">
                        <span className="sr-only">{t.common.actions}</span>
                      </th>
                    )}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {data.results.map((row) => (
                    <tr key={row.id} className="hover:bg-slate-50">
                      {columns.map((column) => (
                        <td
                          key={column.header}
                          className={`px-4 py-2.5 text-slate-800 ${
                            column.align === "right" ? "text-right tabular-nums" : ""
                          }`}
                        >
                          {column.cell(row)}
                        </td>
                      ))}
                      {canEdit && (
                        <td className="whitespace-nowrap px-4 py-2 text-right">
                          <ActionButton variant="ghost" size="sm" onClick={() => openForm(row)}>
                            {t.common.edit}
                          </ActionButton>
                          <ActionButton
                            variant="ghost"
                            size="sm"
                            className="text-red-600 hover:bg-red-50"
                            onClick={() => {
                              setNotice(null);
                              setDeleteMessage(null);
                              setDeleting(row);
                            }}
                          >
                            {t.common.delete}
                          </ActionButton>
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <Pagination page={page} count={data.count} pageSize={PAGE_SIZE} onPage={setPage} />
        </div>
      )}

      <Dialog
        open={editing !== null}
        title={editing?.record ? editTitle : addTitle}
        onClose={() => !saving && setEditing(null)}
      >
        {editing && (
          <form onSubmit={onSubmit} noValidate className="space-y-4">
            <FormError message={formMessage} />
            {renderForm(editing.record, fieldErrorsOf(formError))}
            <div className="flex justify-end gap-2 pt-2">
              <ActionButton variant="secondary" onClick={() => setEditing(null)} disabled={saving}>
                {t.common.cancel}
              </ActionButton>
              <ActionButton type="submit" loading={saving}>
                {saving ? t.common.saving : t.common.save}
              </ActionButton>
            </div>
          </form>
        )}
      </Dialog>

      <ConfirmDialog
        open={deleting !== null}
        title={t.data.deleteTitle}
        message={deleting ? fill(t.data.deleteText, { name: describe(deleting) }) : ""}
        confirmLabel={t.common.delete}
        busy={deleteBusy}
        error={deleteMessage}
        onConfirm={onDelete}
        onClose={() => !deleteBusy && setDeleting(null)}
      />
    </div>
  );
}

/** 409 Conflict от API (напр. продукт с продажби). */
export function isConflict(error: unknown): boolean {
  return error instanceof ApiError && error.status === 409;
}
