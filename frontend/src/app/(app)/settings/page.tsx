"use client";

import { Building2, KeyRound, Plug, Shield, User, Users, Workflow } from "lucide-react";
import Link from "next/link";

import { SettingsPage } from "@/components/settings/settings-page";
import { HealthPanel } from "@/components/system/health-panel";
import { allowedBy } from "@/components/layout/nav-items";
import { Card } from "@/components/ui/surfaces";
import { useCurrentUser } from "@/hooks/use-current-user";

const SECTIONS: { href: string; title: string; text: string; icon: typeof Building2; permission?: string | string[] }[] = [
  { href: "/settings/organization", title: "Organization", text: "Name, logo, time zone, money format, danger zone", icon: Building2 },
  { href: "/settings/team", title: "Team", text: "Invite people, change roles, seats", icon: Users, permission: "team.manage" },
  { href: "/settings/pipelines", title: "Pipelines", text: "Stages of your sales process", icon: Workflow, permission: "org.settings" },
  { href: "/settings/roles", title: "Roles & Permissions", text: "System roles and your custom roles", icon: KeyRound },
  { href: "/settings/integrations", title: "Integrations", text: "Email, local AI, calendar", icon: Plug, permission: "integrations.manage" },
  { href: "/settings/security", title: "Security", text: "Audit log and who is signed in", icon: Shield, permission: ["audit.view", "team.manage"] },
  { href: "/settings/profile", title: "Profile", text: "Your photo, password, devices, notifications", icon: User },
];

/** Settings overview board: workspace health + shortcuts to every settings page. */
export default function SettingsOverview() {
  const { can } = useCurrentUser();
  return (
    <SettingsPage title="Settings" description="Your workspace at a glance.">
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <section aria-labelledby="sections">
          <h2 id="sections" className="mb-3 text-card-title font-semibold">
            Sections
          </h2>
          <div className="grid gap-3 sm:grid-cols-2">
            {SECTIONS.filter((s) => allowedBy(s.permission, can)).map((s) => (
              <Link key={s.href} href={s.href} className="block rounded-card hover:ring-2 hover:ring-primary/20">
                <Card className="flex h-full gap-3">
                  <s.icon className="mt-0.5 size-5 shrink-0 text-primary" aria-hidden="true" />
                  <span>
                    <span className="block text-body font-semibold">{s.title}</span>
                    <span className="block text-table text-ink-secondary">{s.text}</span>
                  </span>
                </Card>
              </Link>
            ))}
          </div>
        </section>
        <section aria-labelledby="health">
          <h2 id="health" className="mb-3 text-card-title font-semibold">
            Workspace health
          </h2>
          <HealthPanel />
        </section>
      </div>
    </SettingsPage>
  );
}
