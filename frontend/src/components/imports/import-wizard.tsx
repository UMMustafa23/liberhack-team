"use client";

/**
 * Импорт стъпка по стъпка: съпоставяне → преглед → проверка → запис.
 * Нищо не се записва преди „Запиши данните“; проверката и записът ползват едни и същи опции.
 */
import Link from "next/link";
import { useState } from "react";

import { ImportStatusBadge } from "@/components/imports/import-status";
import {
  ActionButton,
  Badge,
  ButtonLink,
  Card,
  CheckboxField,
  FormError,
  inputClass,
  LoadError,
  Notice,
  Spinner,
  Warning,
} from "@/components/ui";
import {
  DEFAULT_IMPORT_OPTIONS,
  importsApi,
  type ColumnMapping,
  type ImportBatch,
  type ImportOptions,
  type ImportResult,
  type MappingInfo,
  type ReportRow,
  type ValidationReport,
} from "@/lib/endpoints/imports";
import { errorMessage, fieldErrorsOf } from "@/lib/errors";
import { formatDate, formatDateTime, formatFileSize } from "@/lib/format";
import { fill, t } from "@/lib/messages";
import { useQuery } from "@/lib/use-query";

const PREVIEW_ROWS = 10;
const STEP_KEYS = ["mapping", "preview", "validation", "confirm"] as const;

function fieldLabel(name: string): string {
  return t.imports.fields[name] ?? name;
}

/** Стойност от прегледа: датите идват в ISO формат. */
function previewValue(value: string, type: string): string {
  if (type === "datetime") return formatDateTime(value);
  if (type === "date") return formatDate(value);
  return value;
}

function issueText(code: string, message: string): string {
  return t.imports.issues[code] ?? message;
}

/** Общо съобщение за грешка, вкл. вложените грешки по съпоставянето. */
function fullError(error: unknown): string {
  const detail = errorMessage(error);
  const nested = Object.values(fieldErrorsOf(error)).flat();
  return [detail, ...nested].filter(Boolean).join(" ") || t.common.unexpectedError;
}

function Stepper({ current }: { current: number }) {
  return (
    <ol className="flex flex-wrap gap-2 text-sm">
      {STEP_KEYS.map((key, index) => {
        const state = index < current ? "done" : index === current ? "current" : "todo";
        return (
          <li
            key={key}
            aria-current={state === "current" ? "step" : undefined}
            className={`flex items-center gap-2 rounded-full px-3 py-1 ${
              state === "current"
                ? "bg-emerald-700 text-white"
                : state === "done"
                  ? "bg-emerald-50 text-emerald-800"
                  : "bg-slate-100 text-slate-500"
            }`}
          >
            <span className="font-semibold">{index + 1}</span>
            {t.imports.steps[key]}
          </li>
        );
      })}
    </ol>
  );
}

function MappingStep({
  businessId,
  info,
  onSaved,
}: {
  businessId: number;
  info: MappingInfo;
  onSaved: (info: MappingInfo) => void;
}) {
  const [mapping, setMapping] = useState<ColumnMapping>(info.mapping);
  const [error, setError] = useState<unknown>(null);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);

  async function save() {
    setSaving(true);
    setError(null);
    setSaved(false);
    try {
      const next = await importsApi.saveMapping(businessId, info.id, mapping);
      setSaved(true);
      onSaved(next);
    } catch (err) {
      setError(err);
    } finally {
      setSaving(false);
    }
  }

  const used = new Set(Object.values(mapping).filter(Boolean));
  const unmapped = info.columns.filter((column) => !used.has(column));
  const missing = info.fields.filter((f) => f.required && !mapping[f.name]).map((f) => fieldLabel(f.name));

  return (
    <Card title={t.imports.mappingTitle}>
      <p className="mb-4 text-sm text-slate-600">{t.imports.mappingIntro}</p>
      <div className="grid gap-3 sm:grid-cols-2">
        {info.fields.map((field) => (
          <label key={field.name} className="block text-sm">
            <span className="mb-1 block font-medium text-slate-700">
              {fieldLabel(field.name)}
              {field.required && <span className="text-red-600"> *</span>}
            </span>
            <select
              value={mapping[field.name] ?? ""}
              onChange={(event) => {
                setSaved(false);
                setMapping({ ...mapping, [field.name]: event.target.value || null });
              }}
              className={inputClass}
            >
              <option value="">{t.imports.notMapped}</option>
              {info.columns.map((column) => (
                <option key={column} value={column}>
                  {column}
                </option>
              ))}
            </select>
          </label>
        ))}
      </div>
      <div className="mt-4 space-y-2">
        {missing.length > 0 && (
          <Warning>{fill(t.imports.missingRequired, { fields: missing.join(", ") })}</Warning>
        )}
        {unmapped.length > 0 && (
          <p className="text-sm text-slate-500">
            {fill(t.imports.unmappedColumns, { columns: unmapped.join(", ") })}
          </p>
        )}
        <FormError message={error ? fullError(error) : null} />
        {saved && <Notice>{t.imports.mappingSaved}</Notice>}
      </div>
      <div className="mt-4 flex justify-end">
        <ActionButton onClick={save} loading={saving} disabled={missing.length > 0}>
          {t.imports.saveMapping}
        </ActionButton>
      </div>
    </Card>
  );
}

function PreviewStep({
  businessId,
  info,
  version,
}: {
  businessId: number;
  info: MappingInfo;
  version: number;
}) {
  const preview = useQuery(`${businessId}|${info.id}|preview|${version}`, (signal) =>
    importsApi.preview(businessId, info.id, PREVIEW_ROWS, signal),
  );
  const fields = info.fields.filter((f) => info.mapping[f.name]);

  return (
    <Card title={t.imports.previewTitle}>
      {preview.error !== undefined && (
        <LoadError message={fullError(preview.error)} onRetry={preview.reload} retryLabel={t.common.retry} />
      )}
      {!preview.data && preview.loading && <Spinner label={t.common.loading} />}
      {preview.data && (
        <>
          <p className="mb-2 text-sm text-slate-600">
            {fill(t.imports.previewRows, {
              shown: preview.data.rows.length,
              total: preview.data.total_rows,
            })}
            {preview.data.rows_with_errors > 0 &&
              ` ${fill(t.imports.previewErrors, { count: preview.data.rows_with_errors })}`}
          </p>
          <div className="overflow-x-auto rounded-xl border border-slate-200">
            <table className="min-w-full divide-y divide-slate-200 text-sm">
              <thead className="bg-slate-50 text-left text-slate-600">
                <tr>
                  <th className="px-3 py-2 font-medium">{t.imports.row}</th>
                  {fields.map((f) => (
                    <th key={f.name} className="px-3 py-2 font-medium">
                      {fieldLabel(f.name)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {preview.data.rows.map((row) => (
                  <tr key={row.row} className={Object.keys(row.errors).length ? "bg-red-50" : ""}>
                    <td className="px-3 py-1.5 text-slate-500">{row.row}</td>
                    {fields.map((f) => (
                      <td key={f.name} className="px-3 py-1.5">
                        {row.values[f.name] != null ? (
                          previewValue(row.values[f.name] as string, f.type)
                        ) : (
                          <span className="text-slate-400">—</span>
                        )}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </Card>
  );
}

function issuesOf(row: ReportRow): { kind: "error" | "warning"; text: string }[] {
  const list: { kind: "error" | "warning"; text: string }[] = [];
  for (const [kind, group] of [
    ["error", row.errors],
    ["warning", row.warnings],
  ] as const) {
    for (const [field, issues] of Object.entries(group)) {
      for (const issue of issues) {
        const prefix = field === "non_field_errors" ? "" : `${fieldLabel(field)}: `;
        list.push({ kind, text: `${prefix}${issueText(issue.code, issue.message)}` });
      }
    }
  }
  return list;
}

const ROW_TONES = {
  valid: "green",
  warning: "amber",
  error: "red",
  zero: "neutral",
  duplicate: "blue",
} as const;

function ReportView({ report }: { report: ValidationReport }) {
  const { summary } = report;
  const counters = [
    "total_rows",
    "will_import",
    "will_reject",
    "will_skip",
    "error_rows",
    "warning_rows",
    "duplicate_rows",
    "zero_rows",
    "new_products",
  ] as const;

  return (
    <div className="space-y-4">
      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {counters
          .filter((key) => key === "total_rows" || key === "will_import" || summary[key] > 0)
          .map((key) => (
            <div key={key} className="rounded-xl bg-slate-50 px-3 py-2">
              <dt className="text-xs text-slate-500">{t.imports.summary[key]}</dt>
              <dd className="text-lg font-semibold text-slate-900 tabular-nums">{summary[key]}</dd>
            </div>
          ))}
      </dl>

      {report.file_warnings.map((warning) => (
        <Warning key={warning.code}>
          {t.imports.fileWarnings[warning.code] ?? warning.message}
          {warning.gaps && warning.gaps.length > 0 && (
            <ul className="mt-1 list-disc pl-5">
              {warning.gaps.map((gap) => (
                <li key={gap.start}>
                  {formatDate(gap.start)} – {formatDate(gap.end)} ({gap.days})
                </li>
              ))}
            </ul>
          )}
        </Warning>
      ))}

      {report.unknown_products && report.unknown_products.length > 0 && (
        <Warning>
          {fill(t.imports.unknownProducts, {
            names: report.unknown_products.map((p) => `${p.name} (${p.rows})`).join(", "),
          })}
        </Warning>
      )}

      {report.rows.length > 0 && (
        <div className="max-h-96 overflow-auto rounded-xl border border-slate-200">
          <table className="min-w-full divide-y divide-slate-200 text-sm">
            <thead className="sticky top-0 bg-slate-50 text-left text-slate-600">
              <tr>
                <th className="px-3 py-2 font-medium">{t.imports.row}</th>
                <th className="px-3 py-2 font-medium">{t.imports.status}</th>
                <th className="px-3 py-2 font-medium" />
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {report.rows.map((row) => (
                <tr key={row.row}>
                  <td className="px-3 py-1.5 align-top text-slate-500">{row.row}</td>
                  <td className="px-3 py-1.5 align-top">
                    <Badge tone={ROW_TONES[row.status]}>{t.imports.rowStatus[row.status] ?? row.status}</Badge>
                  </td>
                  <td className="px-3 py-1.5">
                    <ul className="space-y-0.5">
                      {issuesOf(row).map((issue, index) => (
                        <li
                          key={index}
                          className={issue.kind === "error" ? "text-red-700" : "text-amber-800"}
                        >
                          {issue.text}
                        </li>
                      ))}
                    </ul>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {report.rows_truncated && <p className="text-xs text-slate-500">{t.imports.rowsTruncated}</p>}
    </div>
  );
}

function sameOptions(a: ImportOptions, b: ImportOptions): boolean {
  return (Object.keys(DEFAULT_IMPORT_OPTIONS) as (keyof ImportOptions)[]).every((key) => a[key] === b[key]);
}

function ValidateAndConfirm({
  businessId,
  info,
  initialReport,
  onValidated,
  onDone,
}: {
  businessId: number;
  info: MappingInfo;
  initialReport: ValidationReport | null;
  onValidated: () => void;
  onDone: (result: ImportResult) => void;
}) {
  const [options, setOptions] = useState<ImportOptions>(initialReport?.options ?? DEFAULT_IMPORT_OPTIONS);
  const [report, setReport] = useState<ValidationReport | null>(initialReport);
  const [busy, setBusy] = useState<"validate" | "confirm" | null>(null);
  const [error, setError] = useState<unknown>(null);

  const optionKeys = (Object.keys(DEFAULT_IMPORT_OPTIONS) as (keyof ImportOptions)[]).filter(
    (key) => key !== "create_missing_products" || info.data_type === "sales",
  );
  const stale = report !== null && !sameOptions(report.options, options);

  async function validate() {
    setBusy("validate");
    setError(null);
    try {
      setReport(await importsApi.validate(businessId, info.id, options));
      onValidated();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(null);
    }
  }

  async function confirm() {
    setBusy("confirm");
    setError(null);
    try {
      onDone(await importsApi.confirm(businessId, info.id, options));
    } catch (err) {
      setError(err);
      setBusy(null);
    }
  }

  const canConfirm = report !== null && !stale && report.summary.can_confirm;

  return (
    <>
      <Card title={t.imports.validationTitle}>
        <p className="mb-3 text-sm text-slate-600">{t.imports.validationIntro}</p>
        <div className="mb-4 space-y-2">
          {optionKeys.map((key) => (
            <CheckboxField
              key={key}
              name={key}
              label={t.imports.options[key] ?? key}
              checked={options[key]}
              onChange={(event) => setOptions({ ...options, [key]: event.target.checked })}
            />
          ))}
        </div>
        <div className="flex justify-end">
          <ActionButton
            variant={report && !stale ? "secondary" : "primary"}
            onClick={validate}
            loading={busy === "validate"}
            disabled={busy !== null}
          >
            {busy === "validate" ? t.imports.validating : t.imports.validate}
          </ActionButton>
        </div>
        {report && (
          <div className="mt-4 border-t border-slate-100 pt-4">
            <ReportView report={report} />
          </div>
        )}
      </Card>

      {report && (
        <Card title={t.imports.confirmTitle}>
          <div className="space-y-3">
            {stale && <Warning>{t.imports.revalidateHint}</Warning>}
            {!stale &&
              report.summary.blocking.map((code) => (
                <Warning key={code}>{t.imports.blocking[code] ?? code}</Warning>
              ))}
            <FormError message={error ? fullError(error) : null} />
            <div className="flex justify-end">
              <ActionButton onClick={confirm} loading={busy === "confirm"} disabled={!canConfirm || busy !== null}>
                {busy === "confirm" ? t.imports.confirming : t.imports.confirm}
              </ActionButton>
            </div>
          </div>
        </Card>
      )}
      {!report && <FormError message={error ? fullError(error) : null} />}
    </>
  );
}

const RECORDS_PATH: Record<string, string> = {
  products: "/data/products",
  sales: "/data/sales",
  expenses: "/data/expenses",
  reviews: "/data/reviews",
};

function Finished({ batch, result }: { batch: ImportBatch; result: ImportResult["result"] | null }) {
  if (batch.status === "failed") {
    return (
      <Card>
        <FormError message={batch.error_message || t.imports.failed} />
      </Card>
    );
  }
  return (
    <Card>
      <div className="space-y-3">
        <Notice>{t.imports.completed}</Notice>
        <p className="text-sm text-slate-700">
          {fill(t.imports.resultText, {
            imported: result?.imported ?? batch.imported_records,
            rejected: result?.rejected ?? batch.rejected_records,
            skipped: result?.skipped ?? 0,
            created: result?.created_products ?? 0,
          })}
        </p>
        <ButtonLink href={RECORDS_PATH[batch.data_type] ?? "/data"} variant="secondary">
          {t.imports.goToRecords}
        </ButtonLink>
      </div>
    </Card>
  );
}

interface Loaded {
  batch: ImportBatch;
  mapping: MappingInfo | null;
  report: ValidationReport | null;
}

async function loadImport(businessId: number, id: number, signal: AbortSignal): Promise<Loaded> {
  const batch = await importsApi.get(businessId, id, signal);
  if (batch.status === "completed" || batch.status === "failed") {
    return { batch, mapping: null, report: null };
  }
  const [mapping, report] = await Promise.all([
    importsApi.mapping(businessId, id, signal),
    batch.status === "validated" ? importsApi.validation(businessId, id, signal) : Promise.resolve(null),
  ]);
  return { batch, mapping, report };
}

export function ImportWizard({ businessId, importId }: { businessId: number; importId: number }) {
  const loaded = useQuery(`${businessId}|import|${importId}`, (signal) =>
    loadImport(businessId, importId, signal),
  );
  // Ново съпоставяне обезсилва прегледа и проверката — те се зареждат наново.
  const [mappingState, setMappingState] = useState<{ info: MappingInfo; version: number } | null>(null);
  const [result, setResult] = useState<ImportResult | null>(null);
  const [validated, setValidated] = useState(false);

  if (loaded.error !== undefined) {
    return <LoadError message={fullError(loaded.error)} onRetry={loaded.reload} retryLabel={t.common.retry} />;
  }
  if (!loaded.data) return <Spinner label={t.common.loading} />;

  const batch = result ?? loaded.data.batch;
  const info = mappingState?.info ?? loaded.data.mapping;
  const version = mappingState?.version ?? 0;
  const finished = batch.status === "completed" || batch.status === "failed";
  const report = mappingState ? null : loaded.data.report;

  // Прегледът се показва сам след съпоставянето, затова следващата стъпка е проверката.
  const step = finished ? STEP_KEYS.length : !info?.confirmed ? 0 : report || validated ? 3 : 2;
  const status = result ? result.status : mappingState ? (validated ? "validated" : "mapped") : batch.status;

  return (
    <div className="space-y-4">
      <Link href="/data/imports" className="text-sm text-slate-600 hover:underline">
        {t.imports.backToList}
      </Link>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-slate-900">{batch.file_name}</h2>
          <p className="text-sm text-slate-500">
            {t.imports.dataTypes[batch.data_type]} · {batch.file_type.toUpperCase()} ·{" "}
            {formatFileSize(batch.file_size)} · {batch.row_count} {t.imports.rows.toLowerCase()}
          </p>
        </div>
        <ImportStatusBadge status={status} />
      </div>
      <Stepper current={step} />

      {finished && <Finished batch={batch} result={result?.result ?? null} />}

      {!finished && info && (
        <>
          <MappingStep
            businessId={businessId}
            info={info}
            onSaved={(next) => {
              setValidated(false);
              setMappingState({ info: next, version: version + 1 });
            }}
          />
          {info.confirmed && (
            <>
              <PreviewStep businessId={businessId} info={info} version={version} />
              <ValidateAndConfirm
                key={version}
                businessId={businessId}
                info={info}
                initialReport={report}
                onValidated={() => setValidated(true)}
                onDone={setResult}
              />
            </>
          )}
        </>
      )}
    </div>
  );
}
