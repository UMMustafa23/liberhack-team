"use client";

/**
 * Защита на маршрутите в браузъра. Истинската проверка на достъпа е в
 * Django API — тук само пренасочваме към правилната страница.
 */
import { usePathname, useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";

import { FullPageSpinner } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { t } from "@/lib/messages";

/** Само за влезли потребители; с requireBusiness — и с поне един бизнес. */
export function RequireAuth({
  children,
  requireBusiness = false,
}: {
  children: ReactNode;
  requireBusiness?: boolean;
}) {
  const { status, businesses } = useAuth();
  const router = useRouter();
  const pathname = usePathname();
  const needsOnboarding = requireBusiness && status === "authenticated" && businesses.length === 0;

  useEffect(() => {
    if (status === "anonymous") {
      router.replace(`/login?next=${encodeURIComponent(pathname)}`);
    } else if (needsOnboarding) {
      router.replace("/onboarding");
    }
  }, [status, needsOnboarding, pathname, router]);

  if (status !== "authenticated" || needsOnboarding) {
    return <FullPageSpinner label={t.common.loading} />;
  }
  return <>{children}</>;
}

/** Страници за гости (вход, регистрация): влезлият потребител отива нататък. */
export function GuestOnly({ children, next }: { children: ReactNode; next: string }) {
  const { status, businesses } = useAuth();
  const router = useRouter();
  const target = businesses.length === 0 ? "/onboarding" : next;

  useEffect(() => {
    if (status === "authenticated") router.replace(target);
  }, [status, target, router]);

  if (status !== "anonymous") return <FullPageSpinner label={t.common.loading} />;
  return <>{children}</>;
}
