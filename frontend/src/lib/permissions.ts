"use client";

import { useAuth } from "@/lib/auth";
import type { Business, BusinessRole } from "@/lib/types";

/** Роли, които могат да променят данните и да импортират (както в API). */
const EDIT_ROLES: readonly BusinessRole[] = ["owner", "editor"];

export function canEdit(role: BusinessRole | undefined): boolean {
  return role !== undefined && EDIT_ROLES.includes(role);
}

/**
 * Избраният бизнес на страниците в (app). Там RequireAuth гарантира, че има бизнес.
 * Скриването на бутоните е само удобство — правата се проверяват в API.
 */
export function useCurrentBusiness(): { business: Business; canEdit: boolean } {
  const { currentBusiness } = useAuth();
  if (!currentBusiness) throw new Error("useCurrentBusiness requires a selected business.");
  return { business: currentBusiness, canEdit: canEdit(currentBusiness.my_role) };
}
