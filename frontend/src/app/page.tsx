"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { FullPageSpinner } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { t } from "@/lib/messages";

// Началната страница само пренасочва според състоянието на входа.
export default function HomePage() {
  const { status, businesses } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (status === "anonymous") router.replace("/login");
    else if (status === "authenticated") {
      router.replace(businesses.length === 0 ? "/onboarding" : "/dashboard");
    }
  }, [status, businesses.length, router]);

  return <FullPageSpinner label={t.common.loading} />;
}
