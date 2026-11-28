import { Suspense } from "react";

import { PricingView } from "./pricing-view";

// Периодът е в адреса (useSearchParams) — нужна е граница Suspense.
export default function PricingPage() {
  return (
    <Suspense>
      <PricingView />
    </Suspense>
  );
}
