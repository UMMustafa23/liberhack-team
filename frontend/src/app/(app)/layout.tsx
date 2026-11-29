import type { ReactNode } from "react";

import { AppHeader } from "@/components/app-header";
import { RequireAuth } from "@/components/guards";

// Всички страници на приложението изискват вход и поне един бизнес.
export default function AppLayout({ children }: { children: ReactNode }) {
  return (
    <RequireAuth requireBusiness>
      <AppHeader />
      <div className="mx-auto max-w-6xl px-4 py-8">{children}</div>
    </RequireAuth>
  );
}
