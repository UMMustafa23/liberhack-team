import type { Metadata } from "next";
import { Suspense } from "react";

import { t } from "@/lib/messages";

import { AnalyticsView } from "./analytics-view";

export const metadata: Metadata = { title: t.analytics.title };

// Периодът е в адреса (useSearchParams) — нужна е граница Suspense.
export default function AnalyticsPage() {
  return (
    <Suspense>
      <AnalyticsView />
    </Suspense>
  );
}
