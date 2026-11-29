"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";

import { AuthCard, Button, Field, FormError, Notice } from "@/components/ui";
import { authApi } from "@/lib/api";
import { errorMessage, fieldErrorsOf } from "@/lib/errors";
import { t } from "@/lib/messages";

export default function ForgotPasswordPage() {
  const [error, setError] = useState<unknown>(null);
  const [submitting, setSubmitting] = useState(false);
  const [sent, setSent] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setSubmitting(true);
    setError(null);
    try {
      await authApi.requestPasswordReset(String(form.get("email")));
      // Отговорът е еднакъв за съществуващ и несъществуващ имейл.
      setSent(true);
    } catch (err) {
      setError(err);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AuthCard title={t.auth.forgotTitle}>
      {sent ? (
        <Notice>{t.auth.forgotSent}</Notice>
      ) : (
        <form onSubmit={onSubmit} className="space-y-4" noValidate>
          <p className="text-sm text-slate-600">{t.auth.forgotIntro}</p>
          <FormError message={error ? errorMessage(error) : null} />
          <Field
            label={t.auth.email}
            name="email"
            type="email"
            autoComplete="email"
            required
            errors={fieldErrorsOf(error).email}
          />
          <Button type="submit" loading={submitting}>
            {t.auth.forgotSubmit}
          </Button>
        </form>
      )}
      <p className="mt-6 text-center text-sm">
        <Link href="/login" className="text-emerald-700 hover:underline">
          {t.auth.backToLogin}
        </Link>
      </p>
    </AuthCard>
  );
}
