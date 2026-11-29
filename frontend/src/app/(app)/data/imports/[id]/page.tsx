"use client";

import { useParams } from "next/navigation";

import { ImportWizard } from "@/components/imports/import-wizard";
import { Notice } from "@/components/ui";
import { t } from "@/lib/messages";
import { useCurrentBusiness } from "@/lib/permissions";

export default function ImportPage() {
  const { business, canEdit } = useCurrentBusiness();
  const params = useParams<{ id: string }>();
  const importId = Number.parseInt(params.id, 10);

  if (!canEdit) return <Notice>{t.imports.editorsOnly}</Notice>;
  if (!Number.isFinite(importId)) return <Notice>{t.common.notFound}</Notice>;
  return <ImportWizard businessId={business.id} importId={importId} />;
}
