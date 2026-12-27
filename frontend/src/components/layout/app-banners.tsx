"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { AlertTriangle, MailWarning } from "lucide-react";
import { useState } from "react";

import { useCurrentUser } from "@/hooks/use-current-user";
import { resendVerification } from "@/services/auth";
import { getHealthReport } from "@/services/health";

/**
 * Thin banners above every page (States board, Phase 11):
 * - the background worker or local AI is down (from the health check, every minute),
 * - the email address isn't confirmed yet.
 */
export function AppBanners() {
  const { me } = useCurrentUser();
  const health = useQuery({
    queryKey: ["health", "banner"],
    queryFn: getHealthReport,
    refetchInterval: 60_000,
    retry: false,
    enabled: Boolean(me),
  });
  const down = new Set(health.data?.dependencies.filter((d) => d.status === "down").map((d) => d.name));

  return (
    <>
      {down.has("celery_worker") ? (
        <Banner tone="danger" icon={<AlertTriangle aria-hidden="true" />}>
          The background worker is offline. Emails, imports, automations and AI jobs wait until it is back
          (run <code className="font-mono">make up</code>).
        </Banner>
      ) : down.has("ollama") ? (
        <Banner tone="warning" icon={<AlertTriangle aria-hidden="true" />}>
          Local AI (Ollama) isn’t reachable. New AI tasks wait and retry; open the Ollama app on this Mac.
        </Banner>
      ) : null}
      {me && me.user.email_verified === false ? <VerifyBanner email={me.user.email} /> : null}
    </>
  );
}

function VerifyBanner({ email }: { email: string }) {
  const [sentMessage, setSentMessage] = useState<string | null>(null);
  const resend = useMutation({ mutationFn: resendVerification, onSuccess: (r) => setSentMessage(r.message) });
  return (
    <Banner tone="warning" icon={<MailWarning aria-hidden="true" />}>
      Please confirm your email: we sent a link to <strong>{email}</strong>.{" "}
      {sentMessage ? (
        <span>{sentMessage}</span>
      ) : (
        <button
          type="button"
          className="cursor-pointer font-semibold underline disabled:opacity-60"
          disabled={resend.isPending}
          onClick={() => resend.mutate()}
        >
          Send it again
        </button>
      )}
      {resend.error ? <span className="ml-2">{resend.error.message}</span> : null}
    </Banner>
  );
}

function Banner({ tone, icon, children }: { tone: "danger" | "warning"; icon: React.ReactNode; children: React.ReactNode }) {
  return (
    <div
      role="status"
      className={
        tone === "danger"
          ? "flex items-start gap-2 border-b border-danger-border bg-danger-bg px-6 py-2 text-table text-danger-ink [&_svg]:mt-0.5 [&_svg]:size-4 [&_svg]:shrink-0"
          : "flex items-start gap-2 border-b border-warning-border bg-warning-bg px-6 py-2 text-table text-warning-ink [&_svg]:mt-0.5 [&_svg]:size-4 [&_svg]:shrink-0"
      }
    >
      {icon}
      <p>{children}</p>
    </div>
  );
}
