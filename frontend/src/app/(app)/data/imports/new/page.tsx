"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { ActionButton, Card, FieldMessages, FormError, inputClass, Notice, SelectField } from "@/components/ui";
import { IMPORT_MAX_FILE_MB } from "@/lib/config";
import { IMPORT_DATA_TYPES, importsApi, type ImportDataType } from "@/lib/endpoints/imports";
import { errorMessage, fieldErrorsOf } from "@/lib/errors";
import { fill, t } from "@/lib/messages";
import { useCurrentBusiness } from "@/lib/permissions";

export default function NewImportPage() {
  const { business, canEdit } = useCurrentBusiness();
  const router = useRouter();
  const [error, setError] = useState<unknown>(null);
  const [uploading, setUploading] = useState(false);
  const [missingFile, setMissingFile] = useState(false);

  if (!canEdit) return <Notice>{t.imports.editorsOnly}</Notice>;

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const file = form.get("file");
    const dataType = String(form.get("data_type")) as ImportDataType;
    if (!(file instanceof File) || !file.name) {
      setMissingFile(true);
      return;
    }
    setMissingFile(false);
    setUploading(true);
    setError(null);
    try {
      const batch = await importsApi.upload(business.id, file, dataType);
      router.push(`/data/imports/${batch.id}`);
    } catch (err) {
      setError(err);
      setUploading(false);
    }
  }

  const fields = fieldErrorsOf(error);

  return (
    <div className="max-w-xl space-y-4">
      <Link href="/data/imports" className="text-sm text-slate-600 hover:underline">
        {t.imports.backToList}
      </Link>
      <Card title={t.imports.title}>
        <form onSubmit={onSubmit} noValidate className="space-y-4">
          <FormError message={error ? errorMessage(error) : null} />
          <SelectField label={t.imports.dataType} name="data_type" defaultValue="sales" errors={fields.data_type}>
            {IMPORT_DATA_TYPES.map((type) => (
              <option key={type} value={type}>
                {t.imports.dataTypes[type]}
              </option>
            ))}
          </SelectField>
          <div>
            <label htmlFor="file" className="mb-1 block text-sm font-medium text-slate-700">
              {t.imports.file}
            </label>
            <input
              id="file"
              name="file"
              type="file"
              required
              accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
              aria-invalid={missingFile || fields.file?.length ? true : undefined}
              aria-describedby="file-hint"
              className={`${inputClass} file:mr-3 file:rounded-md file:border-0 file:bg-emerald-50 file:px-3 file:py-1 file:text-emerald-800`}
            />
            <FieldMessages errors={missingFile ? [t.imports.chooseFile] : fields.file} />
            <p id="file-hint" className="mt-1 text-xs text-slate-500">
              {fill(t.imports.fileHint, { size: IMPORT_MAX_FILE_MB })}
            </p>
          </div>
          <div className="flex justify-end">
            <ActionButton type="submit" loading={uploading}>
              {uploading ? t.imports.uploading : t.imports.upload}
            </ActionButton>
          </div>
        </form>
      </Card>
    </div>
  );
}
