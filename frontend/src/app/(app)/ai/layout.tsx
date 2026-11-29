import type { Metadata } from "next";
import type { ReactNode } from "react";

import { AiShell } from "@/components/ai/ai-shell";
import { t } from "@/lib/messages";

export const metadata: Metadata = { title: t.ai.title };

export default function AiLayout({ children }: { children: ReactNode }) {
  return <AiShell>{children}</AiShell>;
}
