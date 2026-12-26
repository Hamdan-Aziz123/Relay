"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ShieldCheck } from "lucide-react";
import { useState } from "react";

import { OrgSessionsCard } from "@/components/settings/org-sessions";
import { SettingsPage } from "@/components/settings/settings-page";
import { EmptyState } from "@/components/shared/empty-state";
import { FormAlert } from "@/components/shared/form-alert";
import { Button } from "@/components/ui/button";
import { NativeSelect } from "@/components/ui/form-controls";
import { Card, CardHeader, Skeleton } from "@/components/ui/surfaces";
import { useCurrentUser } from "@/hooks/use-current-user";
import { formatDateTime } from "@/lib/dates";
import { getAuditLog } from "@/services/organization-admin";

/** Security tab: who is signed in (team.manage, Phase 10) and who changed what (audit.view).
 * Your own sessions are on the Profile tab. */
export default function SecurityPage() {
  const { can, me } = useCurrentUser();
  const [action, setAction] = useState("");
  const [page, setPage] = useState(1);
  const allowed = can("audit.view");
  const log = useQuery({
    queryKey: ["audit-log", action, page],
    queryFn: () => getAuditLog({ action: action || undefined, page }),
    placeholderData: keepPreviousData,
    enabled: allowed,
  });
  const pages = Math.max(1, Math.ceil((log.data?.total ?? 0) / 50));

  return (
    <SettingsPage title="Security" description="Who is signed in, and an audit log of important changes.">
      {can("team.manage") ? <OrgSessionsCard /> : null}
      {!allowed ? (
        can("team.manage") ? null : (
          <EmptyState icon={ShieldCheck} title="No access" description="Only Admins and the Owner see this page." />
        )
      ) : (
        <Card className="p-0">
          <div className="flex flex-wrap items-center gap-3 border-b border-border px-5 py-4">
            <CardHeader title="Audit log" description="Entries can't be edited or deleted, not even by Relay itself." />
            <NativeSelect
              aria-label="Filter by action"
              className="ml-auto w-64"
              value={action}
              onChange={(e) => {
                setAction(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All actions</option>
              {log.data?.actions.map((a) => (
                <option key={a} value={a}>
                  {a}
                </option>
              ))}
            </NativeSelect>
          </div>
          {log.isError ? (
            <FormAlert error={log.error} className="m-4" />
          ) : log.isPending ? (
            <Skeleton className="m-4 h-48" />
          ) : log.data.items.length === 0 ? (
            <p className="p-6 text-center text-table text-ink-muted">No entries.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[760px] text-table">
                <thead className="border-b border-border text-left text-label font-medium uppercase tracking-[0.04em] text-ink-muted">
                  <tr>
                    <th className="px-5 py-2.5">When</th>
                    <th className="px-3 py-2.5">Who</th>
                    <th className="px-3 py-2.5">Action</th>
                    <th className="px-3 py-2.5">Details</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {log.data.items.map((entry) => (
                    <tr key={entry.id} className="align-top">
                      <td className="whitespace-nowrap px-5 py-2.5 text-ink-secondary">
                        {formatDateTime(entry.created_at, me?.organization?.timezone)}
                      </td>
                      <td className="px-3 py-2.5">
                        {entry.actor_name ?? "System"}
                        {entry.ip_address ? <span className="block text-label text-ink-muted">{entry.ip_address}</span> : null}
                      </td>
                      <td className="px-3 py-2.5 font-mono text-[12px]">{entry.action}</td>
                      <td className="max-w-md px-3 py-2.5">
                        <code className="line-clamp-3 break-all text-[12px] text-ink-secondary">
                          {Object.keys(entry.details).length ? JSON.stringify(entry.details) : "—"}
                        </code>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {pages > 1 ? (
            <div className="flex items-center justify-end gap-2 border-t border-border px-5 py-3 text-table">
              <Button variant="secondary" size="sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>
                Previous
              </Button>
              <span className="text-ink-secondary">
                Page {page} of {pages}
              </span>
              <Button variant="secondary" size="sm" disabled={page >= pages} onClick={() => setPage(page + 1)}>
                Next
              </Button>
            </div>
          ) : null}
        </Card>
      )}
    </SettingsPage>
  );
}
