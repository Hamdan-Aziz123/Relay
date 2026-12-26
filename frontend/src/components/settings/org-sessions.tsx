"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MonitorSmartphone } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { FormAlert } from "@/components/shared/form-alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardHeader, Skeleton } from "@/components/ui/surfaces";
import { formatRelative } from "@/lib/dates";
import { describeDevice } from "@/lib/devices";
import { getOrgSessions, revokeOrgSession, type OrgSession } from "@/services/workspace";

/** Settings → Security: who is signed in to this organization right now (team.manage, Phase 10). */
export function OrgSessionsCard() {
  const queryClient = useQueryClient();
  const sessions = useQuery({ queryKey: ["org-sessions"], queryFn: getOrgSessions });
  const [target, setTarget] = useState<OrgSession | null>(null);
  const revoke = useMutation({
    mutationFn: (id: string) => revokeOrgSession(id),
    onSuccess: () => {
      toast.success("Signed out");
      setTarget(null);
      void queryClient.invalidateQueries({ queryKey: ["org-sessions"] });
    },
    onError: (error) => toast.error(error.message),
  });

  return (
    <Card className="mb-6">
      <CardHeader
        title="Signed-in sessions"
        description="Browsers signed in to this organization. Sign out a lost laptop or someone who left."
      />
      {sessions.isError ? (
        <FormAlert error={sessions.error} />
      ) : sessions.isPending ? (
        <Skeleton className="h-24" />
      ) : (
        <ul className="divide-y divide-border">
          {sessions.data.map((s) => (
            <li key={s.id} className="flex flex-wrap items-center gap-3 py-2.5 text-table">
              <MonitorSmartphone className="size-4 shrink-0 text-ink-muted" aria-hidden="true" />
              <span className="min-w-0">
                <span className="font-medium">{s.user_name}</span>
                <span className="text-ink-muted"> · {s.role}</span>
                <span className="block text-label text-ink-muted">
                  {describeDevice(s.user_agent)}
                  {s.ip_address ? ` · ${s.ip_address}` : ""} · active {formatRelative(s.last_seen_at).toLowerCase()}
                </span>
              </span>
              <span className="ml-auto">
                {s.current ? (
                  <Badge tone="green">This browser</Badge>
                ) : s.can_revoke ? (
                  <Button size="sm" variant="destructive-outline" onClick={() => setTarget(s)}>
                    Sign out
                  </Button>
                ) : null}
              </span>
            </li>
          ))}
        </ul>
      )}
      <ConfirmDialog
        open={target !== null}
        onOpenChange={(open) => !open && setTarget(null)}
        title={`Sign out ${target?.user_name ?? ""}?`}
        description="That browser is signed out at once. They can sign in again with their password."
        confirmLabel="Sign out"
        destructive
        loading={revoke.isPending}
        onConfirm={() => target && revoke.mutate(target.id)}
      />
    </Card>
  );
}
