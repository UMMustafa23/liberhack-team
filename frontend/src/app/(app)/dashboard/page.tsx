"use client";

import { useAuth } from "@/lib/auth";
import { t } from "@/lib/messages";

// Временна страница — истинското табло идва в следващата стъпка.
export default function DashboardPage() {
  const { currentBusiness } = useAuth();
  return (
    <main>
      <h1 className="text-2xl font-bold text-slate-900">{t.app.dashboardTitle}</h1>
      {currentBusiness && (
        <p className="mt-1 text-slate-600">
          {currentBusiness.name} · {t.categories[currentBusiness.category]}
        </p>
      )}
      <div className="mt-6 rounded-2xl border border-dashed border-slate-300 bg-white p-8 text-slate-500">
        {t.app.dashboardPlaceholder}
      </div>
    </main>
  );
}
