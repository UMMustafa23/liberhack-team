import { Suspense } from "react";

import { DashboardView } from "./dashboard-view";

// Периодът е в адреса (useSearchParams) — нужна е граница Suspense.
export default function DashboardPage() {
  return (
    <Suspense>
      <DashboardView />
    </Suspense>
  );
}
