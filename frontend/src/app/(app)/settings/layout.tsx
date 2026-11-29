import type { Metadata } from "next";
import type { ReactNode } from "react";

import { t } from "@/lib/messages";

export const metadata: Metadata = { title: t.settings.title };

export default function SettingsLayout({ children }: { children: ReactNode }) {
  return children;
}
