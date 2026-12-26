"use client";

import { useQuery } from "@tanstack/react-query";
import { Check, Lock, Minus, UserCheck } from "lucide-react";

import { SettingsPage } from "@/components/settings/settings-page";
import { FormAlert } from "@/components/shared/form-alert";
import { Badge } from "@/components/ui/badge";
import { Card, Skeleton } from "@/components/ui/surfaces";
import { getRoles, type RolesData } from "@/services/team";

const OWNER_ONLY = new Set(["org.delete"]);

/**
 * Roles & permissions board, read-only. The four system roles are defined in
 * the backend (app/core/permissions.py) and this page draws exactly that table.
 * Custom roles ("Create custom role") come in Phase 9.
 */
export default function RolesPage() {
  const roles = useQuery({ queryKey: ["roles"], queryFn: getRoles });

  return (
    <SettingsPage title="Roles & permissions" description="Decide what each role can see and do in Relay.">
      <p className="mb-4 max-w-3xl text-table text-ink-secondary">
        Permissions are enforced by the server on every request, not just hidden in the interface. System roles can’t
        be edited; custom roles arrive in a later phase.
      </p>
      <Legend />
      {roles.isError ? <FormAlert error={roles.error} /> : null}
      {roles.isPending ? (
        <Skeleton className="h-96 w-full" />
      ) : roles.data ? (
        <RoleMatrix data={roles.data} />
      ) : null}
    </SettingsPage>
  );
}

function Legend() {
  return (
    <div className="mb-5 flex flex-wrap gap-4 text-table text-ink-secondary">
      <span className="flex items-center gap-1.5">
        <Allowed /> Allowed
      </span>
      <span className="flex items-center gap-1.5">
        <Allowed locked /> Allowed, locked (Owner)
      </span>
      <span className="flex items-center gap-1.5">
        <AssignedOnly /> Only for leads assigned to them
      </span>
      <span className="flex items-center gap-1.5">
        <NotAllowed /> Not allowed
      </span>
    </div>
  );
}

function RoleMatrix({ data }: { data: RolesData }) {
  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap gap-2">
        {data.roles.map((role) => (
          <Card key={role.key} className="min-w-[180px] flex-1 p-4">
            <div className="flex items-center justify-between gap-2">
              <span className="text-body font-semibold">{role.name}</span>
              <Badge tone="slate" dot={false}>
                {role.is_system ? "System" : "Custom"}
              </Badge>
            </div>
            <p className="mt-1 text-table text-ink-muted">{role.description}</p>
            <p className="mt-2 text-label text-ink-secondary">
              {role.member_count} member{role.member_count === 1 ? "" : "s"}
            </p>
          </Card>
        ))}
      </div>
      {data.groups.map((group) => (
        <Card key={group.title} className="overflow-x-auto p-0">
          <table className="w-full min-w-[720px] border-separate border-spacing-0 text-table">
            <thead>
              <tr>
                <th scope="col" className="border-b border-border bg-canvas px-4 py-2.5 text-left font-semibold">
                  {group.title}
                </th>
                {data.roles.map((role) => (
                  <th
                    key={role.key}
                    scope="col"
                    className="w-36 border-b border-border bg-canvas px-4 py-2.5 text-center font-medium text-ink-secondary"
                  >
                    {role.name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {group.rows.map((row) => (
                <tr key={row.permission}>
                  <th scope="row" className="border-b border-border px-4 py-2.5 text-left font-normal text-ink">
                    {row.label}
                  </th>
                  {data.roles.map((role) => {
                    const scope = role.permissions[row.permission];
                    return (
                      <td key={role.key} className="border-b border-border px-4 py-2.5 text-center">
                        {scope === "assigned" ? (
                          <AssignedOnly label />
                        ) : scope === "all" ? (
                          <Allowed locked={OWNER_ONLY.has(row.permission)} />
                        ) : (
                          <NotAllowed />
                        )}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      ))}
    </div>
  );
}

function Allowed({ locked = false }: { locked?: boolean }) {
  return (
    <span
      className="inline-flex size-6 items-center justify-center rounded-full bg-success-bg text-success-ink"
      role="img"
      aria-label={locked ? "Allowed, Owner only" : "Allowed"}
    >
      {locked ? <Lock className="size-3.5" aria-hidden="true" /> : <Check className="size-3.5" aria-hidden="true" />}
    </span>
  );
}

function AssignedOnly({ label = false }: { label?: boolean }) {
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-warning-bg px-2 py-0.5 text-label font-medium text-warning-ink">
      <UserCheck className="size-3" aria-hidden="true" />
      {label ? "Assigned only" : <span className="sr-only">Assigned only</span>}
    </span>
  );
}

function NotAllowed() {
  return (
    <span className="inline-flex size-6 items-center justify-center text-ink-disabled" role="img" aria-label="Not allowed">
      <Minus className="size-4" aria-hidden="true" />
    </span>
  );
}
