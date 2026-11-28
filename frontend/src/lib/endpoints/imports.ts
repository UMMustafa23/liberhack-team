/**
 * Импорт на CSV/XLSX (роли editor и owner):
 * качване → съпоставяне на колоните → преглед → проверка → потвърждаване.
 */
import { request } from "@/lib/api";
import { businessPath, type Page } from "./common";

export const IMPORT_DATA_TYPES = ["products", "sales", "expenses", "reviews"] as const;
export type ImportDataType = (typeof IMPORT_DATA_TYPES)[number];

export type ImportStatus = "uploaded" | "mapped" | "validated" | "completed" | "failed";

export interface ImportBatch {
  id: number;
  data_type: ImportDataType;
  file_name: string;
  file_type: "csv" | "xlsx";
  file_size: number;
  status: ImportStatus;
  columns: string[];
  row_count: number;
  imported_records: number;
  rejected_records: number;
  error_message: string;
  validated_at: string | null;
  completed_at: string | null;
  created_at: string;
}

export type ColumnMapping = Record<string, string | null>;

export interface ImportField {
  name: string;
  type: string;
  required: boolean;
}

export interface MappingInfo {
  id: number;
  data_type: ImportDataType;
  status: ImportStatus;
  confirmed: boolean;
  columns: string[];
  fields: ImportField[];
  mapping: ColumnMapping;
  unmapped_columns: string[];
  missing_required: string[];
}

export interface PreviewRow {
  row: number;
  values: Record<string, string | null>;
  errors: Record<string, unknown>;
}

export interface ImportPreview {
  total_rows: number;
  rows: PreviewRow[];
  rows_with_errors: number;
}

export interface ImportOptions {
  skip_invalid_rows: boolean;
  skip_duplicates: boolean;
  create_missing_products: boolean;
  allow_duplicate_file: boolean;
}

export const DEFAULT_IMPORT_OPTIONS: ImportOptions = {
  skip_invalid_rows: false,
  skip_duplicates: true,
  create_missing_products: false,
  allow_duplicate_file: false,
};

export interface RowIssue {
  code: string;
  message: string;
}

export interface ReportRow {
  row: number;
  status: "valid" | "warning" | "error" | "zero" | "duplicate";
  errors: Record<string, RowIssue[]>;
  warnings: Record<string, RowIssue[]>;
}

export interface ValidationReport {
  id: number;
  status: ImportStatus;
  options: ImportOptions;
  summary: {
    total_rows: number;
    valid_rows: number;
    warning_rows: number;
    error_rows: number;
    zero_rows: number;
    duplicate_rows: number;
    will_import: number;
    will_reject: number;
    will_skip: number;
    new_products: number;
    can_confirm: boolean;
    blocking: string[];
  };
  file_warnings: {
    code: string;
    message: string;
    gaps?: { start: string; end: string; days: number }[];
  }[];
  rows: ReportRow[];
  rows_truncated: boolean;
  unknown_products?: { name: string; rows: number; can_create: boolean }[];
}

export interface ImportResult extends ImportBatch {
  result: { imported: number; rejected: number; skipped: number; created_products: number };
}

const imports = (businessId: number, path = "") => businessPath(businessId, `imports/${path}`);

export const importsApi = {
  list: (businessId: number, page: number, signal?: AbortSignal) =>
    request<Page<ImportBatch>>(imports(businessId), { query: { page, page_size: 20 }, signal }),
  get: (businessId: number, id: number, signal?: AbortSignal) =>
    request<ImportBatch>(imports(businessId, `${id}/`), { signal }),
  upload: (businessId: number, file: File, dataType: ImportDataType) => {
    const body = new FormData();
    body.append("file", file);
    body.append("data_type", dataType);
    return request<ImportBatch>(imports(businessId), { method: "POST", body });
  },
  remove: (businessId: number, id: number) =>
    request<void>(imports(businessId, `${id}/`), { method: "DELETE" }),
  mapping: (businessId: number, id: number, signal?: AbortSignal) =>
    request<MappingInfo>(imports(businessId, `${id}/mapping/`), { signal }),
  saveMapping: (businessId: number, id: number, mapping: ColumnMapping) =>
    request<MappingInfo>(imports(businessId, `${id}/mapping/`), {
      method: "PUT",
      body: { mapping },
    }),
  preview: (businessId: number, id: number, rows: number, signal?: AbortSignal) =>
    request<ImportPreview>(imports(businessId, `${id}/preview/`), { query: { rows }, signal }),
  validate: (businessId: number, id: number, options: ImportOptions) =>
    request<ValidationReport>(imports(businessId, `${id}/validate/`), {
      method: "POST",
      body: options,
    }),
  validation: (businessId: number, id: number, signal?: AbortSignal) =>
    request<ValidationReport>(imports(businessId, `${id}/validation/`), { signal }),
  confirm: (businessId: number, id: number, options: ImportOptions) =>
    request<ImportResult>(imports(businessId, `${id}/confirm/`), {
      method: "POST",
      body: options,
    }),
};
