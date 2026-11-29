"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { ConfirmDialog } from "@/components/dialog";
import { QuerySection } from "@/components/query-section";
import { ActionButton, Card, FormError, Notice } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { membersApi, type Member } from "@/lib/endpoints/settings";
import { errorMessage, fieldErrorsOf } from "@/lib/errors";
import { formatDate } from "@/lib/format";
import { fill, t } from "@/lib/messages";
import type { Business, BusinessRole } from "@/lib/types";
import { useQuery } from "@/lib/use-query";

const ROLES: BusinessRole[] = ["owner", "editor", "viewer"];

function memberName(member: Member): string {
  const name = `${member.user.first_name} ${member.user.last_name}`.trim();
  return name || member.user.email;
}

function failure(error: unknown): string {
  const fields = fieldErrorsOf(error);
  return fields.role?.[0] ?? (errorMessage(error) || t.common.unexpectedError);
}

/** Участници и роли: всеки член вижда списъка, собственикът сменя роли и премахва. */
export function MembersCard({ business }: { business: Business }) {
  const { user, updateBusiness, removeBusiness } = useAuth();
  const router = useRouter();
  const isOwner = business.my_role === "owner";
  const members = useQuery(`${business.id}|members`, (signal) => membersApi.list(business.id, signal));
  const [busyId, setBusyId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [removing, setRemoving] = useState<Member | null>(null);
  const [removeBusy, setRemoveBusy] = useState(false);
  const [removeError, setRemoveError] = useState<string | null>(null);

  async function changeRole(member: Member, role: BusinessRole) {
    setBusyId(member.id);
    setError(null);
    setNotice(null);
    try {
      await membersApi.changeRole(business.id, member.id, role);
      if (member.user.id === user?.id) updateBusiness({ ...business, my_role: role });
      setNotice(t.settings.roleChanged);
      members.reload();
    } catch (err) {
      setError(failure(err));
    } finally {
      setBusyId(null);
    }
  }

  async function confirmRemove() {
    if (!removing) return;
    setRemoveBusy(true);
    setRemoveError(null);
    try {
      await membersApi.remove(business.id, removing.id);
      if (removing.user.id === user?.id) {
        removeBusiness(business.id);
        router.replace("/dashboard");
        return;
      }
      setRemoving(null);
      setNotice(t.settings.memberRemoved);
      members.reload();
    } catch (err) {
      setRemoveError(failure(err));
    } finally {
      setRemoveBusy(false);
    }
  }

  const leaving = removing?.user.id === user?.id;

  return (
    <Card title={t.settings.membersTitle}>
      <p className="mb-4 text-sm text-slate-600">{t.settings.membersIntro}</p>
      <div className="mb-3 space-y-2 empty:mb-0">
        <FormError message={error} />
        {notice && <Notice>{notice}</Notice>}
      </div>
      <QuerySection query={members}>
        {(data) => (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-left text-xs uppercase tracking-wide text-slate-500">
                  <th className="py-2 pr-3 font-medium">{t.settings.member}</th>
                  <th className="py-2 pr-3 font-medium">{t.settings.role}</th>
                  <th className="py-2 pr-3 font-medium">{t.settings.since}</th>
                  <th className="py-2 font-medium">
                    <span className="sr-only">{t.common.actions}</span>
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.map((member) => {
                  const isMe = member.user.id === user?.id;
                  return (
                    <tr key={member.id}>
                      <td className="py-2 pr-3">
                        <span className="font-medium text-slate-800">
                          {memberName(member)} {isMe && <span className="font-normal text-slate-500">{t.settings.you}</span>}
                        </span>
                        <span className="block text-xs text-slate-500">{member.user.email}</span>
                      </td>
                      <td className="py-2 pr-3">
                        {isOwner ? (
                          <select
                            aria-label={`${t.settings.role}: ${memberName(member)}`}
                            value={member.role}
                            disabled={busyId !== null}
                            onChange={(event) => changeRole(member, event.target.value as BusinessRole)}
                            className="rounded-lg border border-slate-300 bg-white px-2 py-1 text-sm text-slate-900 disabled:bg-slate-100"
                          >
                            {ROLES.map((role) => (
                              <option key={role} value={role}>
                                {t.roles[role]}
                              </option>
                            ))}
                          </select>
                        ) : (
                          t.roles[member.role]
                        )}
                      </td>
                      <td className="py-2 pr-3 text-slate-600">{formatDate(member.created_at)}</td>
                      <td className="py-2 text-right">
                        {(isOwner || isMe) && (
                          <ActionButton size="sm" variant="ghost" onClick={() => setRemoving(member)}>
                            {isMe ? t.settings.leave : t.settings.remove}
                          </ActionButton>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </QuerySection>
      <p className="mt-3 text-xs text-slate-500">{t.settings.invitesLater}</p>

      <ConfirmDialog
        open={removing !== null}
        title={leaving ? t.settings.leaveTitle : t.settings.removeTitle}
        message={
          removing
            ? leaving
              ? fill(t.settings.leaveText, { name: business.name })
              : fill(t.settings.removeText, { name: memberName(removing) })
            : ""
        }
        confirmLabel={leaving ? t.settings.leave : t.settings.remove}
        busy={removeBusy}
        error={removeError}
        onConfirm={confirmRemove}
        onClose={() => {
          setRemoving(null);
          setRemoveError(null);
        }}
      />
    </Card>
  );
}
