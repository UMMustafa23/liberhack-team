"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState, type FormEvent } from "react";

import { GuestOnly } from "@/components/guards";
import { AuthCard, Button, Field, FormError } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { errorMessage, fieldErrorsOf, safeNextPath } from "@/lib/errors";
import { t } from "@/lib/messages";

export function LoginForm() {
  const { login } = useAuth();
  const next = safeNextPath(useSearchParams().get("next"));
  const [error, setError] = useState<unknown>(null);
  const [submitting, setSubmitting] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setSubmitting(true);
    setError(null);
    try {
      // След успешен вход GuestOnly пренасочва към next (или към онбординг).
      await login(String(form.get("email")), String(form.get("password")));
    } catch (err) {
      setError(err);
      setSubmitting(false);
    }
  }

  const fields = fieldErrorsOf(error);

  return (
    <GuestOnly next={next}>
      <AuthCard title={t.auth.loginTitle}>
        <form onSubmit={onSubmit} className="space-y-4" noValidate>
          <FormError message={error ? errorMessage(error) : null} />
          <Field
            label={t.auth.email}
            name="email"
            type="email"
            autoComplete="email"
            required
            errors={fields.email}
          />
          <Field
            label={t.auth.password}
            name="password"
            type="password"
            autoComplete="current-password"
            required
            errors={fields.password}
          />
          <div className="text-right text-sm">
            <Link href="/forgot-password" className="text-emerald-700 hover:underline">
              {t.auth.forgotPasswordLink}
            </Link>
          </div>
          <Button type="submit" loading={submitting}>
            {t.auth.loginSubmit}
          </Button>
        </form>
        <p className="mt-6 text-center text-sm text-slate-600">
          {t.auth.loginNoAccount}{" "}
          <Link href="/register" className="font-medium text-emerald-700 hover:underline">
            {t.auth.loginToRegister}
          </Link>
        </p>
      </AuthCard>
    </GuestOnly>
  );
}
