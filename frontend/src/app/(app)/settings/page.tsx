"use client";

import { BusinessForm } from "@/components/settings/business-form";
import { MembersCard } from "@/components/settings/members-card";
import { PasswordCard } from "@/components/settings/password-card";
import { Card, PageHeader } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { t } from "@/lib/messages";
import { useCurrentBusiness } from "@/lib/permissions";

export default function SettingsPage() {
  const { business } = useCurrentBusiness();
  const { user } = useAuth();
  return (
    <main className="space-y-6">
      <PageHeader title={t.settings.title} description={t.settings.intro} />
      <div className="grid gap-6 lg:grid-cols-2">
        {/* Нов key при смяна на бизнеса връща формата към неговите стойности. */}
        <BusinessForm key={business.id} business={business} />
        <div className="space-y-6">
          <MembersCard key={business.id} business={business} />
          <Card title={t.settings.profileTitle}>
            <dl className="space-y-1 text-sm">
              <div className="flex justify-between gap-3">
                <dt className="text-slate-600">{t.auth.firstName}</dt>
                <dd className="font-medium text-slate-900">
                  {user ? `${user.first_name} ${user.last_name}`.trim() || "—" : "—"}
                </dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt className="text-slate-600">{t.auth.email}</dt>
                <dd className="font-medium text-slate-900">{user?.email ?? "—"}</dd>
              </div>
            </dl>
          </Card>
          <PasswordCard />
        </div>
      </div>
    </main>
  );
}
