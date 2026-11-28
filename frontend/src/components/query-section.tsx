"use client";

import type { ReactNode } from "react";

import { LoadError, Spinner } from "@/components/ui";
import { errorMessage } from "@/lib/errors";
import { t } from "@/lib/messages";
import type { QueryResult } from "@/lib/use-query";

/** Блок с данни от useQuery: грешка с повторен опит, зареждане или съдържанието. */
export function QuerySection<T>({
  query,
  children,
  errorText,
}: {
  query: QueryResult<T>;
  children: (data: T) => ReactNode;
  /** Свой текст на грешката (напр. за AI кодовете). */
  errorText?: (error: unknown) => string;
}) {
  if (query.error !== undefined) {
    return (
      <LoadError
        message={(errorText ?? errorMessage)(query.error) || t.common.unexpectedError}
        onRetry={query.reload}
        retryLabel={t.common.retry}
      />
    );
  }
  if (!query.data) return <Spinner label={t.common.loading} />;
  return <div className={query.loading ? "opacity-60 transition" : "transition"}>{children(query.data)}</div>;
}
