"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Fragment, type ReactNode } from "react";

import { PageHeader } from "@/components/ui";
import { t } from "@/lib/messages";
import { useCurrentBusiness } from "@/lib/permissions";

const TABS = [
  { href: "/ai/mentor", label: t.ai.tabs.mentor },
  { href: "/ai/reviews", label: t.ai.tabs.reviews },
  { href: "/ai/pricing", label: t.ai.tabs.pricing },
] as const;

/** Заглавие и раздели на AI инструментите. */
export function AiShell({ children }: { children: ReactNode }) {
  const { business } = useCurrentBusiness();
  const pathname = usePathname();
  return (
    <main>
      <PageHeader title={t.ai.title} description={t.ai.intro} />
      <nav className="mb-6 flex flex-wrap gap-1 border-b border-slate-200">
        {TABS.map((tab) => {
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
      {/* При смяна на бизнеса състоянието започва отначало. */}
      <Fragment key={business.id}>{children}</Fragment>
    </main>
  );
}
