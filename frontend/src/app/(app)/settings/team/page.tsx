"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronDown, MoreHorizontal, Search, ShieldAlert, UserPlus, Users } from "lucide-react";
import { useDeferredValue, useState } from "react";
import { toast } from "sonner";

import { InviteMemberDialog, useRoleOptions } from "@/components/settings/invite-member-dialog";
import { SettingsPage } from "@/components/settings/settings-page";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { EmptyState } from "@/components/shared/empty-state";
import { FormAlert } from "@/components/shared/form-alert";
import { Avatar } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input, NativeSelect } from "@/components/ui/form-controls";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/overlays";
import { Card, Skeleton } from "@/components/ui/surfaces";
import { useCurrentUser } from "@/hooks/use-current-user";
import { formatDate, formatExpiry, formatRelative } from "@/lib/dates";
import {
  getTeam,
  resendInvitation,
  revokeInvitation,
  updateMember,
  type AssignableRole,
  type Member,
  type PendingInvitation,
} from "@/services/team";

type Pending =
  | { kind: "deactivate"; member: Member }
  | { kind: "revoke"; invitation: PendingInvitation }
  | null;

/** Team board: members table, filters, invite, role changes, deactivate, pending invitations. */
export default function TeamPage() {
  const { can } = useCurrentUser();
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [role, setRole] = useState("");
  const [status, setStatus] = useState("");
  const [inviteOpen, setInviteOpen] = useState(false);
  const roleOptions = useRoleOptions();
  const [pending, setPending] = useState<Pending>(null);
  const deferredSearch = useDeferredValue(search.trim());

  const allowed = can("team.manage");
  const team = useQuery({
    queryKey: ["team", { search: deferredSearch, role, status }],
    queryFn: () => getTeam({ search: deferredSearch, role, status }),
    placeholderData: keepPreviousData,
    enabled: allowed,
  });

  const refresh = () => void queryClient.invalidateQueries({ queryKey: ["team"] });
  const onError = (error: Error) => toast.error(error.message);

  const memberChange = useMutation({
    mutationFn: (args: { id: string; role_key?: AssignableRole; status?: "active" | "deactivated" }) =>
      updateMember(args.id, { role_key: args.role_key, status: args.status }),
    onSuccess: (_data, args) => {
      refresh();
      setPending(null);
      toast.success(
        args.status === "deactivated"
          ? "Member deactivated and signed out"
          : args.status === "active"
            ? "Member reactivated"
            : "Role updated",
      );
    },
    onError,
  });
  const resend = useMutation({
    mutationFn: resendInvitation,
    onSuccess: () => {
      refresh();
      toast.success("Invitation sent again with a new link");
    },
    onError,
  });
  const revoke = useMutation({
    mutationFn: revokeInvitation,
    onSuccess: () => {
      refresh();
      setPending(null);
      toast.success("Invitation revoked");
    },
    onError,
  });

  if (!allowed) {
    return (
      <SettingsPage title="Team members" description="Invite people, set their role and control access.">
        <EmptyState
          icon={ShieldAlert}
          title="Only Owners and Admins manage the team"
          description="Ask an Admin if you need someone invited or their access changed."
        />
      </SettingsPage>
    );
  }

  const data = team.data;
  const seatsFull = data ? data.seats.used + data.seats.pending >= data.seats.limit : false;

  return (
    <SettingsPage
      title="Team members"
      description="Invite people, set their role and control access."
      actions={
        <Button onClick={() => setInviteOpen(true)} disabled={seatsFull} title={seatsFull ? "All seats are in use" : undefined}>
          <UserPlus aria-hidden="true" /> Invite Member
        </Button>
      }
    >
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <div className="relative w-full max-w-xs">
          <Search className="pointer-events-none absolute left-3 top-3 size-4 text-ink-muted" aria-hidden="true" />
          <Input
            type="search"
            aria-label="Search members"
            placeholder="Search members…"
            className="pl-9"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <div className="w-40">
          <NativeSelect aria-label="Filter by role" value={role} onChange={(e) => setRole(e.target.value)}>
            <option value="">All roles</option>
            <option value="owner">Owner</option>
            {roleOptions.map((option) => (
              <option key={option.key} value={option.key}>
                {option.name}
              </option>
            ))}
          </NativeSelect>
        </div>
        <div className="w-40">
          <NativeSelect aria-label="Filter by status" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">All statuses</option>
            <option value="active">Active</option>
            <option value="deactivated">Deactivated</option>
          </NativeSelect>
        </div>
        {data ? (
          <p className="ml-auto text-table text-ink-muted">
            {data.members.length} member{data.members.length === 1 ? "" : "s"} · {data.seats.used} seats used of{" "}
            {data.seats.limit}
            {data.seats.pending ? ` · ${data.seats.pending} pending` : ""}
          </p>
        ) : null}
      </div>

      {team.isError ? <FormAlert error={team.error} className="mb-4" /> : null}

      <Card className="overflow-x-auto p-0">
        <table className="w-full min-w-[760px] border-separate border-spacing-0 text-table">
          <thead>
            <tr className="text-left text-label font-medium uppercase tracking-[0.04em] text-ink-muted">
              {["Member", "Role", "Status", "Last active", "Joined", ""].map((heading, index) => (
                <th key={heading || index} scope="col" className="border-b border-border bg-canvas px-4 py-2.5 font-medium">
                  {heading || <span className="sr-only">Actions</span>}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {team.isPending
              ? Array.from({ length: 4 }, (_, index) => (
                  <tr key={index}>
                    <td colSpan={6} className="border-b border-border px-4 py-3">
                      <Skeleton className="h-8 w-full" />
                    </td>
                  </tr>
                ))
              : data?.members.map((member) => (
                  <MemberRow
                    key={member.id}
                    member={member}
                    busy={memberChange.isPending}
                    roleOptions={roleOptions}
                    onRoleChange={(roleKey) => memberChange.mutate({ id: member.id, role_key: roleKey })}
                    onDeactivate={() => setPending({ kind: "deactivate", member })}
                    onReactivate={() => memberChange.mutate({ id: member.id, status: "active" })}
                  />
                ))}
          </tbody>
        </table>
        {data && data.members.length === 0 ? (
          <EmptyState
            icon={Users}
            title="No members match"
            description="Try a different search or clear the filters."
            className="m-4"
          />
        ) : null}
      </Card>

      {data && data.invitations.length > 0 ? (
        <Card className="mt-5">
          <h2 className="mb-3 text-card-title font-semibold">Pending invitations · {data.invitations.length}</h2>
          <ul className="flex flex-col divide-y divide-border">
            {data.invitations.map((invitation) => (
              <li key={invitation.id} className="flex flex-wrap items-center gap-3 py-3 first:pt-0 last:pb-0">
                <div className="min-w-0 flex-1">
                  <p className="truncate text-body font-medium">{invitation.email}</p>
                  <p className="text-table text-ink-muted">
                    {invitation.role.name}
                    {invitation.invited_by_name ? ` · invited by ${invitation.invited_by_name}` : ""} ·{" "}
                    {formatExpiry(invitation.expires_at)}
                  </p>
                </div>
                <Badge tone={invitation.status === "pending" ? "amber" : "slate"}>
                  {invitation.status === "pending" ? "Pending" : "Expired"}
                </Badge>
                <Button
                  variant="secondary"
                  size="sm"
                  loading={resend.isPending && resend.variables === invitation.id}
                  onClick={() => resend.mutate(invitation.id)}
                >
                  Resend
                </Button>
                <Button variant="destructive-outline" size="sm" onClick={() => setPending({ kind: "revoke", invitation })}>
                  Revoke
                </Button>
              </li>
            ))}
          </ul>
        </Card>
      ) : null}

      <InviteMemberDialog open={inviteOpen} onOpenChange={setInviteOpen} />
      <ConfirmDialog
        open={pending?.kind === "deactivate"}
        onOpenChange={(open) => !open && setPending(null)}
        title={pending?.kind === "deactivate" ? `Deactivate ${pending.member.full_name}?` : ""}
        description="They’ll be signed out of this organization right away and can’t sign in to it until reactivated. Their leads and history stay."
        confirmLabel="Deactivate member"
        loading={memberChange.isPending}
        onConfirm={() => pending?.kind === "deactivate" && memberChange.mutate({ id: pending.member.id, status: "deactivated" })}
      />
      <ConfirmDialog
        open={pending?.kind === "revoke"}
        onOpenChange={(open) => !open && setPending(null)}
        title="Revoke invitation?"
        description={pending?.kind === "revoke" ? `The link sent to ${pending.invitation.email} will stop working.` : ""}
        confirmLabel="Revoke invitation"
        loading={revoke.isPending}
        onConfirm={() => pending?.kind === "revoke" && revoke.mutate(pending.invitation.id)}
      />
    </SettingsPage>
  );
}

function MemberRow({
  member,
  busy,
  roleOptions,
  onRoleChange,
  onDeactivate,
  onReactivate,
}: {
  member: Member;
  busy: boolean;
  roleOptions: { key: string; name: string; description: string }[];
  onRoleChange: (role: AssignableRole) => void;
  onDeactivate: () => void;
  onReactivate: () => void;
}) {
  const cell = "border-b border-border px-4 py-3 align-middle";
  return (
    <tr className="hover:bg-canvas">
      <td className={cell}>
        <div className="flex items-center gap-3">
          <Avatar name={member.full_name} />
          <div className="min-w-0">
            <p className="truncate font-medium text-ink">
              {member.full_name}
              {member.is_you ? <span className="font-normal text-ink-muted"> (you)</span> : null}
            </p>
            <p className="truncate text-ink-muted">{member.email}</p>
          </div>
        </div>
      </td>
      <td className={cell}>
        {member.can_manage ? (
          <DropdownMenu>
            <DropdownMenuTrigger
              disabled={busy}
              aria-label={`Role of ${member.full_name}: ${member.role.name}. Change role`}
              className="inline-flex cursor-pointer items-center gap-1 rounded-badge border border-border px-2 py-1 hover:bg-canvas"
            >
              {member.role.name}
              <ChevronDown className="size-3.5 text-ink-muted" aria-hidden="true" />
            </DropdownMenuTrigger>
            <DropdownMenuContent>
              {roleOptions.map((option) => (
                <DropdownMenuItem
                  key={option.key}
                  disabled={option.key === member.role.key}
                  onSelect={() => onRoleChange(option.key)}
                >
                  <span>
                    <span className="block font-medium">{option.name}</span>
                    <span className="block text-label text-ink-muted">{option.description}</span>
                  </span>
                </DropdownMenuItem>
              ))}
            </DropdownMenuContent>
          </DropdownMenu>
        ) : (
          <span className="font-medium">{member.role.name}</span>
        )}
      </td>
      <td className={cell}>
        <Badge tone={member.status === "active" ? "green" : "slate"}>
          {member.status === "active" ? "Active" : "Deactivated"}
        </Badge>
      </td>
      <td className={`${cell} text-ink-secondary`}>{member.is_you ? "Now" : formatRelative(member.last_active_at)}</td>
      <td className={`${cell} text-ink-secondary`}>{formatDate(member.joined_at)}</td>
      <td className={`${cell} text-right`}>
        {member.can_manage ? (
          <DropdownMenu>
            <DropdownMenuTrigger
              aria-label={`Actions for ${member.full_name}`}
              className="inline-flex size-8 cursor-pointer items-center justify-center rounded-badge text-ink-muted hover:bg-subtle"
            >
              <MoreHorizontal className="size-4" aria-hidden="true" />
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              {member.status === "active" ? (
                <DropdownMenuItem destructive onSelect={onDeactivate}>
                  Deactivate member
                </DropdownMenuItem>
              ) : (
                <DropdownMenuItem onSelect={onReactivate}>Reactivate member</DropdownMenuItem>
              )}
            </DropdownMenuContent>
          </DropdownMenu>
        ) : null}
      </td>
    </tr>
  );
}
