"use client";

import { useState, type FormEvent } from "react";

import {
  ActionButton,
  Card,
  Field,
  FieldMessages,
  FormError,
  Notice,
  SelectField,
  TextAreaField,
} from "@/components/ui";
import { businessApi } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { errorMessage, fieldErrorsOf } from "@/lib/errors";
import { t } from "@/lib/messages";
import { BUSINESS_CATEGORIES, WEEKDAYS, type Business, type BusinessCategory, type Weekday } from "@/lib/types";

/** Данни за бизнеса и работни дни. Променя само собственикът (както в API). */
export function BusinessForm({ business }: { business: Business }) {
  const { updateBusiness } = useAuth();
  const isOwner = business.my_role === "owner";
  const [workingDays, setWorkingDays] = useState<Weekday[]>(business.working_days);
  const [error, setError] = useState<unknown>(null);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);

  function toggleDay(day: Weekday) {
    setSaved(false);
    setWorkingDays((days) =>
      days.includes(day) ? days.filter((d) => d !== day) : [...days, day].sort((a, b) => a - b),
    );
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setSaving(true);
    setError(null);
    setSaved(false);
    try {
      const updated = await businessApi.update(business.id, {
        name: String(form.get("name") ?? "").trim(),
        category: String(form.get("category")) as BusinessCategory,
        description: String(form.get("description") ?? "").trim(),
        city: String(form.get("city") ?? "").trim(),
        country: String(form.get("country") ?? "").trim(),
        working_days: workingDays,
      });
      updateBusiness(updated);
      setSaved(true);
    } catch (err) {
      setError(err);
    } finally {
      setSaving(false);
    }
  }

  const fields = fieldErrorsOf(error);

  return (
    <Card title={t.settings.businessTitle}>
      <form onSubmit={onSubmit} noValidate className="space-y-4">
        {!isOwner && <p className="text-sm text-slate-500">{t.settings.businessReadOnly}</p>}
        <FormError message={error ? errorMessage(error) || null : null} />
        {saved && <Notice>{t.settings.businessSaved}</Notice>}
        <fieldset disabled={!isOwner || saving} className="space-y-4">
          <Field
            label={t.onboarding.name}
            name="name"
            defaultValue={business.name}
            maxLength={200}
            required
            errors={fields.name}
          />
          <div className="grid gap-4 sm:grid-cols-2">
            <SelectField
              label={t.onboarding.category}
              name="category"
              defaultValue={business.category}
              errors={fields.category}
            >
              {BUSINESS_CATEGORIES.map((value) => (
                <option key={value} value={value}>
                  {t.categories[value]}
                </option>
              ))}
            </SelectField>
            <div>
              <p className="mb-1 block text-sm font-medium text-slate-700">{t.onboarding.currency}</p>
              <p className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-slate-700">
                {t.currencies[business.currency]}
              </p>
              <p className="mt-1 text-xs text-slate-500">{t.settings.currencyFixed}</p>
            </div>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label={t.onboarding.city} name="city" defaultValue={business.city} maxLength={100} errors={fields.city} />
            <Field
              label={t.onboarding.country}
              name="country"
              defaultValue={business.country}
              maxLength={2}
              hint={t.onboarding.countryHint}
              errors={fields.country}
            />
          </div>
          <TextAreaField
            label={t.onboarding.description}
            name="description"
            defaultValue={business.description}
            optional
            errors={fields.description}
          />
          <div>
            <p id="working-days-label" className="mb-2 text-sm font-medium text-slate-700">
              {t.onboarding.workingDays}
            </p>
            <div role="group" aria-labelledby="working-days-label" className="flex flex-wrap gap-2">
              {WEEKDAYS.map((day) => {
                const active = workingDays.includes(day);
                return (
                  <button
                    key={day}
                    type="button"
                    aria-pressed={active}
                    onClick={() => toggleDay(day)}
                    className={`h-10 w-12 rounded-lg border text-sm font-medium transition disabled:cursor-not-allowed disabled:opacity-60 ${
                      active
                        ? "border-emerald-700 bg-emerald-700 text-white"
                        : "border-slate-300 bg-white text-slate-700 hover:border-emerald-600"
                    }`}
                  >
                    {t.weekdaysShort[day]}
                  </button>
                );
              })}
            </div>
            <p className="mt-1 text-xs text-slate-500">{t.settings.workingDaysHint}</p>
            <FieldMessages errors={fields.working_days} />
          </div>
        </fieldset>
        {isOwner && (
          <ActionButton type="submit" loading={saving}>
            {t.common.save}
          </ActionButton>
        )}
      </form>
    </Card>
  );
}
