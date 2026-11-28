"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useState } from "react";

import { useAuth } from "@/lib/auth";
import { t } from "@/lib/messages";

const NEW_BUSINESS = "new";

const NAV_ITEMS = [
  { href: "/dashboard", label: t.nav.dashboard },
  { href: "/data", label: t.nav.data },
  { href: "/analytics", label: t.nav.analytics },
  { href: "/ai", label: t.nav.ai },
  { href: "/recommendations", label: t.nav.recommendations },
  { href: "/settings", label: t.nav.settings },
] as const;

function MainNav() {
  const pathname = usePathname();
  return (
    <nav aria-label={t.app.mainNav} className="flex flex-wrap items-center gap-1 text-sm">
      {NAV_ITEMS.map((item) => {
        const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
        return (
          <Link
            key={item.href}
            href={item.href}
            aria-current={active ? "page" : undefined}
            className={`rounded-lg px-3 py-1.5 font-medium transition ${
              active ? "bg-emerald-50 text-emerald-800" : "text-slate-600 hover:bg-slate-100"
            }`}
          >
            {item.label}
          </Link>
        );
      })}
    </nav>
  );
}

export function AppHeader() {
  const { user, businesses, currentBusiness, selectBusiness, logout } = useAuth();
  const router = useRouter();
  const [loggingOut, setLoggingOut] = useState(false);

  async function onLogout() {
    setLoggingOut(true);
    try {
      await logout();
      router.replace("/login");
    } catch {
      setLoggingOut(false);
    }
  }

  function onBusinessChange(value: string) {
    if (value === NEW_BUSINESS) router.push("/onboarding");
    else selectBusiness(Number(value));
  }

  return (
    <header className="border-b border-slate-200 bg-white">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-4 px-4 py-3">
        <Link href="/dashboard" className="font-bold text-emerald-700">
          {t.appName}
        </Link>

        <MainNav />

        <label className="flex items-center gap-2 text-sm text-slate-600">
          <span className="sr-only sm:not-sr-only">{t.app.business}:</span>
          <select
            value={currentBusiness?.id ?? ""}
            onChange={(event) => onBusinessChange(event.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-slate-900"
          >
            {businesses.map((business) => (
              <option key={business.id} value={business.id}>
                {business.name} ({t.roles[business.my_role]})
              </option>
            ))}
            <option value={NEW_BUSINESS}>{t.app.addBusiness}</option>
          </select>
        </label>

        <div className="ml-auto flex items-center gap-4 text-sm">
          <span className="hidden text-slate-600 sm:inline">
            {user?.first_name} {user?.last_name}
          </span>
          <button
            type="button"
            onClick={onLogout}
            disabled={loggingOut}
            className="rounded-lg border border-slate-300 px-3 py-1.5 font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60"
          >
            {t.auth.logout}
          </button>
        </div>
      </div>
    </header>
  );
}
