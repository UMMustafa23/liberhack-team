"use client";

import Link from "next/link";
import { useState } from "react";

import { ConfirmDialog, Pagination } from "@/components/dialog";
import { ImportStatusBadge } from "@/components/imports/import-status";
import {
  ButtonLink,
  EmptyState,
  LoadError,
  Notice,
  Spinner,
  ActionButton,
} from "@/components/ui";
import { importsApi, type ImportBatch } from "@/lib/endpoints/imports";
import { errorMessage } from "@/lib/errors";
import { formatDateTime, formatFileSize } from "@/lib/format";
import { fill, t } from "@/lib/messages";
import { useCurrentBusiness } from "@/lib/permissions";
import { useQuery } from "@/lib/use-query";

const PAGE_SIZE = 20;

export default function ImportsPage() {
  const { business, canEdit } = useCurrentBusiness();
  const [page, setPage] = useState(1);
  const [deleting, setDeleting] = useState<ImportBatch | null>(null);
  const [deleteBusy, setDeleteBusy] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const list = useQuery(canEdit ? `${business.id}|imports|${page}` : null, (signal) =>
    importsApi.list(business.id, page, signal),
  );

  if (!canEdit) return <Notice>{t.imports.editorsOnly}</Notice>;

  async function onDelete() {
    if (!deleting) return;
    setDeleteBusy(true);
    setDeleteError(null);
    try {
      await importsApi.remove(business.id, deleting.id);
      setDeleting(null);
      list.reload();
    } catch (error) {
      setDeleteError(errorMessage(error) || t.common.unexpectedError);
    } finally {
      setDeleteBusy(false);
    }
  }

  const data = list.data;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-semibold text-slate-900">{t.imports.historyTitle}</h2>
        <ButtonLink href="/data/imports/new">{t.imports.newImport}</ButtonLink>
      </div>

      {list.error !== undefined && (
        <LoadError
          message={errorMessage(list.error) || t.common.unexpectedError}
          onRetry={list.reload}
          retryLabel={t.common.retry}
        />
      )}
      {!data && list.loading && <Spinner label={t.common.loading} />}

      {data && data.results.length === 0 && <EmptyState>{t.imports.empty}</EmptyState>}

      {data && data.results.length > 0 && (
        <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white shadow-sm">
          <table className="min-w-full divide-y divide-slate-200 text-sm">
            <thead className="bg-slate-50 text-left text-slate-600">
              <tr>
                <th className="px-4 py-2.5 font-medium">{t.imports.file}</th>
                <th className="px-4 py-2.5 font-medium">{t.imports.dataType}</th>
                <th className="px-4 py-2.5 font-medium">{t.imports.status}</th>
                <th className="px-4 py-2.5 text-right font-medium">{t.imports.rows}</th>
                <th className="px-4 py-2.5 font-medium">{t.imports.result}</th>
                <th className="px-4 py-2.5 font-medium">{t.imports.created}</th>
                <th className="px-4 py-2.5">
                  <span className="sr-only">{t.common.actions}</span>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.results.map((batch) => {
                const done = batch.status === "completed";
                return (
                  <tr key={batch.id} className="hover:bg-slate-50">
                    <td className="px-4 py-2.5">
                      <span className="font-medium text-slate-900">{batch.file_name}</span>
                      <span className="block text-xs text-slate-500">
                        {batch.file_type.toUpperCase()} · {formatFileSize(batch.file_size)}
                      </span>
                    </td>
                    <td className="px-4 py-2.5">{t.imports.dataTypes[batch.data_type]}</td>
                    <td className="px-4 py-2.5">
                      <ImportStatusBadge status={batch.status} />
                    </td>
                    <td className="px-4 py-2.5 text-right tabular-nums">{batch.row_count}</td>
                    <td className="px-4 py-2.5 text-slate-600">
                      {done
                        ? fill(t.imports.resultShort, {
                            imported: batch.imported_records,
                            rejected: batch.rejected_records,
                          })
                        : "—"}
                    </td>
                    <td className="px-4 py-2.5 text-slate-600">{formatDateTime(batch.created_at)}</td>
                    <td className="whitespace-nowrap px-4 py-2 text-right">
                      <Link
                        href={`/data/imports/${batch.id}`}
                        className="rounded-lg px-2.5 py-1 text-sm font-medium text-emerald-700 hover:bg-emerald-50"
                      >
                        {done || batch.status === "failed" ? t.imports.open : t.imports.continue}
                      </Link>
                      {!done && (
                        <ActionButton
                          variant="ghost"
                          size="sm"
                          className="text-red-600 hover:bg-red-50"
                          onClick={() => {
                            setDeleteError(null);
                            setDeleting(batch);
                          }}
                        >
                          {t.common.delete}
                        </ActionButton>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {data && <Pagination page={page} count={data.count} pageSize={PAGE_SIZE} onPage={setPage} />}

      <ConfirmDialog
        open={deleting !== null}
        title={t.imports.deleteTitle}
        message={deleting ? fill(t.imports.deleteText, { name: deleting.file_name }) : ""}
        confirmLabel={t.common.delete}
        busy={deleteBusy}
        error={deleteError}
        onConfirm={onDelete}
        onClose={() => !deleteBusy && setDeleting(null)}
      />
    </div>
  );
}
