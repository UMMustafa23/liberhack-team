import { Badge } from "@/components/ui";
import type { ImportStatus } from "@/lib/endpoints/imports";
import { t } from "@/lib/messages";

const TONES = {
  uploaded: "neutral",
  mapped: "blue",
  validated: "amber",
  completed: "green",
  failed: "red",
} as const satisfies Record<ImportStatus, string>;

export function ImportStatusBadge({ status }: { status: ImportStatus }) {
  return <Badge tone={TONES[status]}>{t.imports.statuses[status] ?? status}</Badge>;
}
