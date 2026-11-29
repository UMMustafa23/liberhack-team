/** Участници в бизнеса: списък — всеки член, смяна на роля и премахване — owner. */
import { request } from "@/lib/api";
import type { BusinessRole } from "@/lib/types";
import { businessPath } from "./common";

export interface Member {
  id: number;
  user: { id: number; email: string; first_name: string; last_name: string };
  role: BusinessRole;
  created_at: string;
}

export const membersApi = {
  list: (businessId: number, signal?: AbortSignal) =>
    request<Member[]>(businessPath(businessId, "members/"), { signal }),
  changeRole: (businessId: number, id: number, role: BusinessRole) =>
    request<Member>(businessPath(businessId, `members/${id}/`), { method: "PATCH", body: { role } }),
  remove: (businessId: number, id: number) =>
    request<void>(businessPath(businessId, `members/${id}/`), { method: "DELETE" }),
};
