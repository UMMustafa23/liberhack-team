"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Fragment, type ReactNode } from "react";

import { PageHeader } from "@/components/ui";
import { t } from "@/lib/messages";
import { useCurrentBusiness } from "@/lib/permissions";

const TABS = [
  { href: "/data/products", label: t.data.tabs.products, editorsOnly: false },
  { href: "/data/sales", label: t.data.tabs.sales, editorsOnly: false },
  { href: "/data/expenses", label: t.data.tabs.expenses, editorsOnly: false },
  { href: "/data/reviews", label: t.data.tabs.reviews, editorsOnly: false },
  { href: "/data/imports", label: t.data.tabs.imports, editorsOnly: true },
] as const;

/** Заглавие и раздели на Data Center. */
export function DataShell({ children }: { children: ReactNode }) {
  const { business, canEdit } = useCurrentBusiness();
  const pathname = usePathname();

  return (
    <main>
      <PageHeader title={t.data.title} description={t.data.intro} />
      <nav className="mb-6 flex flex-wrap gap-1 border-b border-slate-200">
        {TABS.filter((tab) => canEdit || !tab.editorsOnly).map((tab) => {
          const active = pathname === tab.href || pathname.startsWith(`${tab.href}/`);
          return (
            <Link
              key={tab.href}
              href={tab.href}
              aria-current={active ? "page" : undefined}
              className={`-mb-px border-b-2 px-4 py-2 text-sm font-medium transition ${
                active
                  ? "border-emerald-700 text-emerald-800"
                  : "border-transparent text-slate-600 hover:text-slate-900"
              }`}
            >
              {tab.label}
            </Link>
          );
        })}
      </nav>
      {/* При смяна на бизнеса филтрите и страницата започват отначало. */}
      <Fragment key={business.id}>{children}</Fragment>
    </main>
  );
}
