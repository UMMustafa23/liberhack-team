import type { Metadata } from "next";
import { Suspense } from "react";

import { t } from "@/lib/messages";

import { RecommendationsView } from "./recommendations-view";

export const metadata: Metadata = { title: t.recommendations.title };

// Филтрите са в адреса (useSearchParams) — нужна е граница Suspense.
export default function RecommendationsPage() {
  return (
    <Suspense>
      <RecommendationsView />
    </Suspense>
  );
}
