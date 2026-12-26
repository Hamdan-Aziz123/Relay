"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { CircleCheck, CircleX, Mail, ShieldAlert, Sparkles, WifiOff } from "lucide-react";
import Link from "next/link";
import { toast } from "sonner";

import { DevFlagsCard } from "@/components/automations/dev-flags-card";
import { CalendarSettingsCard } from "@/components/calendar/calendar-settings-card";
import { SettingsPage } from "@/components/settings/settings-page";
import { EmptyState } from "@/components/shared/empty-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardHeader, Skeleton } from "@/components/ui/surfaces";
import { useCurrentUser } from "@/hooks/use-current-user";
import { getAIStatus } from "@/services/ai";
import { sendTestEmail } from "@/services/inbox";

/** Integrations board: local AI (Ollama), email (Mailpit), the calendar and developer switches. */
export default function IntegrationsPage() {
  const { can } = useCurrentUser();
  const allowed = can("integrations.manage");
  const ai = useQuery({ queryKey: ["ai-agent", "status"], queryFn: getAIStatus, enabled: allowed && can("ai_agent.configure") });
  const test = useMutation({
    mutationFn: sendTestEmail,
    onSuccess: (result) => (result.ok ? toast.success(`Test email sent to ${result.to}`) : toast.error(result.message)),
    onError: (error) => toast.error(error.message),
  });

  if (!allowed) {
    return (
      <SettingsPage title="Integrations" description="Connect the services Relay uses.">
        <EmptyState icon={ShieldAlert} title="Only Owners and Admins manage integrations" description="Ask an Admin if a connection needs to change." />
      </SettingsPage>
    );
  }

  return (
    <SettingsPage title="Integrations" description="Connect the services Relay uses. Everything here runs locally and free.">
      <div className="grid gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader
            title="Email · Mailpit"
            description="In development every email Relay sends lands in Mailpit, a local test inbox. Nothing reaches real customers."
            action={<Mail className="size-5 text-ink-muted" aria-hidden="true" />}
          />
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="secondary" loading={test.isPending} onClick={() => test.mutate()}>
              Send test email
            </Button>
            <Button variant="ghost" asChild>
              <a href="http://localhost:8025" target="_blank" rel="noreferrer">
                Open Mailpit
              </a>
            </Button>
          </div>
          {test.data ? (
            <p className={test.data.ok ? "mt-3 flex items-start gap-2 text-table text-success-ink" : "mt-3 flex items-start gap-2 text-table text-danger-ink"}>
              {test.data.ok ? <CircleCheck className="mt-0.5 size-4 shrink-0" aria-hidden="true" /> : <CircleX className="mt-0.5 size-4 shrink-0" aria-hidden="true" />}
              {test.data.message}
            </p>
          ) : null}
        </Card>
        <Card>
          <CardHeader
            title="AI · Ollama"
            description="Relay’s AI runs on your own computer through Ollama. No paid AI service."
            action={<Sparkles className="size-5 text-ai" aria-hidden="true" />}
          />
          {ai.isPending && ai.fetchStatus !== "idle" ? (
            <Skeleton className="h-10" />
          ) : ai.data ? (
            ai.data.available && ai.data.model_installed ? (
              <p className="flex items-center gap-2 text-table text-success-ink">
                <CircleCheck className="size-4" aria-hidden="true" /> Connected · {ai.data.configured_model}
                <Badge tone="slate" dot={false}>
                  {ai.data.models.length} model{ai.data.models.length === 1 ? "" : "s"} installed
                </Badge>
              </p>
            ) : (
              <p className="flex items-start gap-2 text-table text-warning-ink">
                <WifiOff className="mt-0.5 size-4 shrink-0" aria-hidden="true" /> {ai.data.message ?? "AI service unavailable."}
              </p>
            )
          ) : null}
          <Button variant="secondary" className="mt-3" asChild>
            <Link href="/ai-agent">AI Agent settings</Link>
          </Button>
        </Card>
        <CalendarSettingsCard canEdit={can("org.settings")} />
        <DevFlagsCard canEdit={can("org.settings")} />
      </div>
    </SettingsPage>
  );
}
