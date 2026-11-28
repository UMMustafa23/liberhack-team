import type { Metadata } from "next";
import type { ReactNode } from "react";

import { DataShell } from "@/components/data/data-shell";
import { t } from "@/lib/messages";

export const metadata: Metadata = { title: t.data.title };

export default function DataLayout({ children }: { children: ReactNode }) {
  return <DataShell>{children}</DataShell>;
}
