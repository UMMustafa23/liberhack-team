"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { RequireAuth } from "@/components/guards";
import { Button, Field, FieldMessages, FormError } from "@/components/ui";
import { businessApi } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { errorMessage, fieldErrorsOf } from "@/lib/errors";
import { t } from "@/lib/messages";
import {
  BUSINESS_CATEGORIES,
  CURRENCIES,
  WEEKDAYS,
  type BusinessCategory,
  type Currency,
  type Weekday,
} from "@/lib/types";

const selectClass =
  "block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-slate-900 shadow-sm outline-none focus:border-emerald-600 focus:ring-2 focus:ring-emerald-600/20";

function OnboardingForm() {
  const { businesses, addBusiness } = useAuth();
  const router = useRouter();
  const [workingDays, setWorkingDays] = useState<Weekday[]>([0, 1, 2, 3, 4, 5]);
  const [error, setError] = useState<unknown>(null);
  const [submitting, setSubmitting] = useState(false);
  const isFirstBusiness = businesses.length === 0;

  function toggleDay(day: Weekday) {
    setWorkingDays((days) =>
      days.includes(day) ? days.filter((d) => d !== day) : [...days, day].sort((a, b) => a - b),
    );
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setSubmitting(true);
    setError(null);
    try {
      const business = await businessApi.create({
        name: String(form.get("name")).trim(),
        category: String(form.get("category")) as BusinessCategory,
        description: String(form.get("description") ?? "").trim(),
        city: String(form.get("city") ?? "").trim(),
        country: String(form.get("country") ?? "").trim(),
        currency: String(form.get("currency")) as Currency,
        working_days: workingDays,
      });
      addBusiness(business);
      router.replace("/dashboard");
    } catch (err) {
      setError(err);
      setSubmitting(false);
    }
  }

  const fields = fieldErrorsOf(error);

  return (
    <main className="mx-auto max-w-2xl px-4 py-12">
      <p className="mb-1 text-sm font-semibold text-emerald-700">{t.appName}</p>
      <h1 className="text-2xl font-bold text-slate-900">
        {isFirstBusiness ? t.onboarding.title : t.onboarding.addAnotherTitle}
      </h1>
      {isFirstBusiness && <p className="mt-2 text-slate-600">{t.onboarding.intro}</p>}

      <form
        onSubmit={onSubmit}
        noValidate
        className="mt-8 space-y-5 rounded-2xl border border-slate-200 bg-white p-8 shadow-sm"
      >
        <FormError message={error ? errorMessage(error) : null} />
        <Field label={t.onboarding.name} name="name" maxLength={200} required errors={fields.name} />

        <div className="grid gap-5 sm:grid-cols-2">
          <div>
            <label htmlFor="category" className="mb-1 block text-sm font-medium text-slate-700">
              {t.onboarding.category}
            </label>
            <select id="category" name="category" defaultValue="other" className={selectClass}>
              {BUSINESS_CATEGORIES.map((value) => (
                <option key={value} value={value}>
                  {t.categories[value]}
                </option>
              ))}
            </select>
            <FieldMessages errors={fields.category} />
          </div>
          <div>
            <label htmlFor="currency" className="mb-1 block text-sm font-medium text-slate-700">
              {t.onboarding.currency}
            </label>
            <select id="currency" name="currency" defaultValue="EUR" className={selectClass}>
              {CURRENCIES.map((value) => (
                <option key={value} value={value}>
                  {t.currencies[value]}
                </option>
              ))}
            </select>
            <FieldMessages errors={fields.currency} />
          </div>
        </div>

        <div className="grid gap-5 sm:grid-cols-2">
          <Field label={t.onboarding.city} name="city" maxLength={100} errors={fields.city} />
          <Field
            label={t.onboarding.country}
            name="country"
            defaultValue="BG"
            maxLength={2}
            hint={t.onboarding.countryHint}
            errors={fields.country}
          />
        </div>

        <div>
          <label htmlFor="description" className="mb-1 block text-sm font-medium text-slate-700">
            {t.onboarding.description}{" "}
            <span className="font-normal text-slate-400">({t.common.optional})</span>
          </label>
          <textarea
            id="description"
            name="description"
            rows={3}
            placeholder={t.onboarding.descriptionPlaceholder}
            className={selectClass}
          />
          <FieldMessages errors={fields.description} />
        </div>

        <fieldset>
          <legend className="mb-2 text-sm font-medium text-slate-700">
            {t.onboarding.workingDays}
          </legend>
          <div className="flex flex-wrap gap-2">
            {WEEKDAYS.map((day) => {
              const active = workingDays.includes(day);
              return (
                <button
                  key={day}
                  type="button"
                  aria-pressed={active}
                  onClick={() => toggleDay(day)}
                  className={`h-10 w-12 rounded-lg border text-sm font-medium transition ${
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
          <FieldMessages errors={fields.working_days} />
        </fieldset>

        <Button type="submit" loading={submitting}>
          {t.onboarding.submit}
        </Button>
        {!isFirstBusiness && (
          <p className="text-center text-sm">
            <Link href="/dashboard" className="text-slate-600 hover:underline">
              {t.common.cancel}
            </Link>
          </p>
        )}
      </form>
    </main>
  );
}

export default function OnboardingPage() {
  return (
    <RequireAuth>
      <OnboardingForm />
    </RequireAuth>
  );
}
