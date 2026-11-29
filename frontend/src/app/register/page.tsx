"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";

import { GuestOnly } from "@/components/guards";
import { AuthCard, Button, Field, FormError } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { errorMessage, fieldErrorsOf } from "@/lib/errors";
import { t } from "@/lib/messages";

export default function RegisterPage() {
  const { register } = useAuth();
  const [error, setError] = useState<unknown>(null);
  const [submitting, setSubmitting] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setSubmitting(true);
    setError(null);
    try {
      // Новият профил няма бизнес — GuestOnly пренасочва към онбординг.
      await register({
        first_name: String(form.get("first_name")),
        last_name: String(form.get("last_name")),
        email: String(form.get("email")),
        password: String(form.get("password")),
        password_confirm: String(form.get("password_confirm")),
      });
    } catch (err) {
      setError(err);
      setSubmitting(false);
    }
  }

  const fields = fieldErrorsOf(error);

  return (
    <GuestOnly next="/onboarding">
      <AuthCard title={t.auth.registerTitle}>
        <form onSubmit={onSubmit} className="space-y-4" noValidate>
          <FormError message={error ? errorMessage(error) : null} />
          <div className="grid gap-4 sm:grid-cols-2">
            <Field
              label={t.auth.firstName}
              name="first_name"
              autoComplete="given-name"
              maxLength={150}
              required
              errors={fields.first_name}
            />
            <Field
              label={t.auth.lastName}
              name="last_name"
              autoComplete="family-name"
              maxLength={150}
              required
              errors={fields.last_name}
            />
          </div>
          <Field
            label={t.auth.email}
            name="email"
            type="email"
            autoComplete="email"
            maxLength={254}
            required
            errors={fields.email}
          />
          <Field
            label={t.auth.password}
            name="password"
            type="password"
            autoComplete="new-password"
            maxLength={128}
            required
            hint={t.auth.passwordHint}
            errors={fields.password}
          />
          <Field
            label={t.auth.passwordConfirm}
            name="password_confirm"
            type="password"
            autoComplete="new-password"
            maxLength={128}
            required
            errors={fields.password_confirm}
          />
          <Button type="submit" loading={submitting}>
            {t.auth.registerSubmit}
          </Button>
        </form>
        <p className="mt-6 text-center text-sm text-slate-600">
          {t.auth.registerHasAccount}{" "}
          <Link href="/login" className="font-medium text-emerald-700 hover:underline">
            {t.auth.registerToLogin}
          </Link>
        </p>
      </AuthCard>
    </GuestOnly>
  );
}
