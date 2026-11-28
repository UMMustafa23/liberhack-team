import { ApiError } from "@/lib/api";
import { errorMessage } from "@/lib/errors";
import { fill, lookup, t } from "@/lib/messages";

/**
 * Съобщение за грешка на AI заявка по кода от backend (английският `detail`
 * не се показва). Непознат код → общото съобщение за грешка.
 */
export function aiErrorMessage(error: unknown): string {
  if (!(error instanceof ApiError)) return t.common.unexpectedError;
  if (error.isNetworkError) return t.common.networkError;
  if (error.status === 403) return t.common.forbidden;
  const code = error.code ?? "";
  if (code === "ai_rate_limited" || error.status === 429) {
    return error.retryAfter
      ? fill(t.aiErrors.rateLimitedIn, { seconds: error.retryAfter })
      : t.aiErrors.ai_rate_limited;
  }
  if (code === "not_enough_reviews") {
    const body = error.body as { reviews_with_text?: number } | null;
    return fill(t.aiErrors.not_enough_reviews, { found: body?.reviews_with_text ?? 0 });
  }
  const known = lookup(t.aiErrors, code);
  if (known) return known;
  if (error.status === 502) return t.aiErrors.ai_provider_error;
  if (error.status === 503) return t.aiErrors.ai_not_configured;
  return errorMessage(error) || t.common.unexpectedError;
}

/** Текст за записан неуспешен опит (error_code в историята). */
export function aiFailureText(code: string): string {
  return lookup(t.aiErrors, code) ?? t.aiErrors.ai_provider_error;
}
