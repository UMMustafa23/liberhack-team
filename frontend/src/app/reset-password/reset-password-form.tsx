"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState, type FormEvent } from "react";

import { AuthCard, Button, Field, FormError, Notice } from "@/components/ui";
import { authApi } from "@/lib/api";
import { errorMessage, fieldErrorsOf } from "@/lib/errors";
import { t } from "@/lib/messages";

// Линкът от писмото е /reset-password?uid=...&token=... (PASSWORD_RESET_FRONTEND_PATH).
export function ResetPasswordForm() {
  const params = useSearchParams();
  const uid = params.get("uid") ?? "";
  const token = params.get("token") ?? "";
  const [error, setError] = useState<unknown>(null);
  const [submitting, setSubmitting] = useState(false);
  const [done, setDone] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setSubmitting(true);
    setError(null);
    try {
      await authApi.confirmPasswordReset({
        uid,
        token,
        new_password: String(form.get("new_password")),
        new_password_confirm: String(form.get("new_password_confirm")),
      });
      setDone(true);
    } catch (err) {
      setError(err);
    } finally {
      setSubmitting(false);
    }
  }

  const fields = fieldErrorsOf(error);
  // Грешен или изтекъл линк — backend го връща като грешка по token/uid.
  const linkInvalid = !uid || !token || Boolean(fields.token || fields.uid);

  if (done) {
    return (
      <AuthCard title={t.auth.resetTitle}>
        <Notice>{t.auth.resetDone}</Notice>
        <p className="mt-6 text-center text-sm">
          <Link href="/login" className="font-medium text-emerald-700 hover:underline">
            {t.auth.backToLogin}
          </Link>
        </p>
      </AuthCard>
    );
  }

  if (linkInvalid) {
    return (
      <AuthCard title={t.auth.resetTitle}>
        <FormError message={t.auth.resetInvalidLink} />
        <p className="mt-6 text-center text-sm">
          <Link href="/forgot-password" className="font-medium text-emerald-700 hover:underline">
            {t.auth.resetRequestNew}
          </Link>
        </p>
      </AuthCard>
    );
  }

  return (
    <AuthCard title={t.auth.resetTitle}>
      <form onSubmit={onSubmit} className="space-y-4" noValidate>
        <FormError message={error ? errorMessage(error) : null} />
        <Field
          label={t.auth.newPassword}
          name="new_password"
          type="password"
          autoComplete="new-password"
          maxLength={128}
          required
          hint={t.auth.passwordHint}
          errors={fields.new_password}
        />
        <Field
          label={t.auth.newPasswordConfirm}
          name="new_password_confirm"
          type="password"
          autoComplete="new-password"
          maxLength={128}
          required
          errors={fields.new_password_confirm}
        />
        <Button type="submit" loading={submitting}>
          {t.auth.resetSubmit}
        </Button>
      </form>
    </AuthCard>
  );
}
