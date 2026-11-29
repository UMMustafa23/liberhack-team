"use client";

import { useState, type FormEvent } from "react";

import { ActionButton, Card, Field, FormError, Notice } from "@/components/ui";
import { authApi } from "@/lib/api";
import { errorMessage, fieldErrorsOf } from "@/lib/errors";
import { t } from "@/lib/messages";

export function PasswordCard() {
  const [error, setError] = useState<unknown>(null);
  const [saving, setSaving] = useState(false);
  const [done, setDone] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    setSaving(true);
    setError(null);
    setDone(false);
    try {
      await authApi.changePassword({
        current_password: String(form.get("current_password") ?? ""),
        new_password: String(form.get("new_password") ?? ""),
        new_password_confirm: String(form.get("new_password_confirm") ?? ""),
      });
      formElement.reset();
      setDone(true);
    } catch (err) {
      setError(err);
    } finally {
      setSaving(false);
    }
  }

  const fields = fieldErrorsOf(error);

  return (
    <Card title={t.settings.passwordTitle}>
      <form onSubmit={onSubmit} noValidate className="space-y-4">
        <FormError message={error ? errorMessage(error) || null : null} />
        {done && <Notice>{t.settings.passwordChanged}</Notice>}
        <Field
          label={t.settings.currentPassword}
          name="current_password"
          type="password"
          autoComplete="current-password"
          required
          errors={fields.current_password}
        />
        <Field
          label={t.settings.newPassword}
          name="new_password"
          type="password"
          autoComplete="new-password"
          required
          hint={t.auth.passwordHint}
          errors={fields.new_password}
        />
        <Field
          label={t.settings.newPasswordConfirm}
          name="new_password_confirm"
          type="password"
          autoComplete="new-password"
          required
          errors={fields.new_password_confirm}
        />
        <ActionButton type="submit" loading={saving}>
          {t.settings.changePassword}
        </ActionButton>
      </form>
    </Card>
  );
}
