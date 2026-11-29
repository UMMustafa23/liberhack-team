import { ApiError } from "@/lib/api";
import { t } from "@/lib/messages";

/** Общо съобщение за грешка, подходящо за показване над формата. */
export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.isNetworkError) return t.common.networkError;
    if (error.status === 429) return t.common.tooManyRequests;
    if (error.detail) return error.detail;
    // Има само грешки по полета — те се показват до самите полета.
    if (Object.keys(error.fieldErrors).length > 0) return "";
  }
  return t.common.unexpectedError;
}

export function fieldErrorsOf(error: unknown): Record<string, string[]> {
  return error instanceof ApiError ? error.fieldErrors : {};
}

/** Пренасочване само към вътрешен път (защита от open redirect чрез ?next=). */
export function safeNextPath(value: string | null, fallback = "/dashboard"): string {
  if (!value || !value.startsWith("/") || value.startsWith("//") || value.startsWith("/\\")) {
    return fallback;
  }
  return value;
}
