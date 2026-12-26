"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Lock, Minus, Plus, Trash2, UserCheck } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { SettingsPage } from "@/components/settings/settings-page";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { FormAlert } from "@/components/shared/form-alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input, NativeSelect } from "@/components/ui/form-controls";
import { Dialog, DialogContent } from "@/components/ui/overlays";
import { Card, Skeleton } from "@/components/ui/surfaces";
import { cn } from "@/lib/utils";
import {
  createRole,
  deleteRole,
  getRoles,
  updateRole,
  type PermissionChoice,
  type RoleInfo,
  type RolesData,
} from "@/services/team";

type Editing = { key: string; name: string; description: string; permissions: Record<string, PermissionChoice> };

/**
 * Roles & permissions board. The four system roles come from the backend
 * (app/core/permissions.py) and can't be edited. Admins and the Owner can add
 * custom roles (e.g. "Listing Coordinator"): copy a role, then pick Allowed /
 * Assigned only / Not allowed for each permission. The server enforces every
 * choice on every request.
 */
export default function RolesPage() {
  const queryClient = useQueryClient();
  const roles = useQuery({ queryKey: ["roles"], queryFn: getRoles });
  const [creating, setCreating] = useState(false);
  const [editing, setEditing] = useState<Editing | null>(null);
  const [deleting, setDeleting] = useState<RoleInfo | null>(null);
  const done = (data: RolesData | null, message: string) => {
    if (data) queryClient.setQueryData(["roles"], data);
    else void queryClient.invalidateQueries({ queryKey: ["roles"] });
    void queryClient.invalidateQueries({ queryKey: ["team"] });
    toast.success(message);
  };
  const save = useMutation({
    mutationFn: (e: Editing) =>
      updateRole(e.key, { name: e.name.trim(), description: e.description.trim(), permissions: e.permissions }),
    onSuccess: (data) => {
      setEditing(null);
      done(data, "Role saved. Members get the new permissions on their next click.");
    },
  });
  const remove = useMutation({
    mutationFn: (role: RoleInfo) => deleteRole(role.key),
    onSuccess: () => {
      setDeleting(null);
      setEditing(null);
      done(null, "Role deleted");
    },
    onError: (error) => toast.error(error.message),
  });

  const data = roles.data;
  return (
    <SettingsPage
      title="Roles & permissions"
      description="Decide what each role can see and do in Relay."
      actions={
        data?.can_manage ? (
          <Button onClick={() => setCreating(true)}>
            <Plus aria-hidden="true" /> Create custom role
          </Button>
        ) : null
      }
    >
      <p className="mb-4 max-w-3xl text-table text-ink-secondary">
        Permissions are enforced by the server on every request, not just hidden in the interface. System roles can’t
        be edited, but you can copy one into a custom role and change it.
      </p>
      <Legend />
      {roles.isError ? <FormAlert error={roles.error} /> : null}
      {roles.isPending ? <Skeleton className="h-96 w-full" /> : null}
      {data ? (
        <>
          {editing ? (
            <Card className="mb-4 flex flex-wrap items-end gap-3 border-primary/40 bg-info-bg/30">
              <label className="block min-w-52 flex-1 text-table font-medium">
                Role name
                <Input className="mt-1.5" maxLength={60} value={editing.name} onChange={(e) => setEditing({ ...editing, name: e.target.value })} />
              </label>
              <label className="block min-w-64 flex-[2] text-table font-medium">
                Description
                <Input
                  className="mt-1.5"
                  maxLength={200}
                  value={editing.description}
                  onChange={(e) => setEditing({ ...editing, description: e.target.value })}
                />
              </label>
              <div className="flex gap-2">
                <Button variant="ghost" onClick={() => setEditing(null)}>
                  Discard
                </Button>
                <Button loading={save.isPending} disabled={editing.name.trim().length < 2} onClick={() => save.mutate(editing)}>
                  Save role
                </Button>
              </div>
              {save.error ? <FormAlert error={save.error} className="w-full" /> : null}
              <p className="w-full text-label text-ink-secondary">Change the cells in the highlighted column below.</p>
            </Card>
          ) : null}
          <RoleMatrix
            data={data}
            editing={editing}
            onEdit={(role) =>
              setEditing({
                key: role.key,
                name: role.name,
                description: role.description,
                permissions: Object.fromEntries(
                  data.groups.flatMap((g) => g.rows).map((r) => [r.permission, role.permissions[r.permission] ?? "none"]),
                ),
              })
            }
            onChange={(permission, value) =>
              editing && setEditing({ ...editing, permissions: { ...editing.permissions, [permission]: value } })
            }
            onDelete={setDeleting}
          />
        </>
      ) : null}
      {data ? (
        <CreateRoleDialog
          open={creating}
          onOpenChange={setCreating}
          roles={data.roles}
          onCreated={(next, name) => {
            done(next, `Role “${name}” created`);
            const role = next.roles.find((r) => r.name === name);
            if (role) {
              setEditing({
                key: role.key,
                name: role.name,
                description: role.description,
                permissions: Object.fromEntries(
                  next.groups.flatMap((g) => g.rows).map((r) => [r.permission, role.permissions[r.permission] ?? "none"]),
                ),
              });
            }
          }}
        />
      ) : null}
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title={`Delete “${deleting?.name ?? ""}”?`}
        description="Only roles nobody uses can be deleted. Give its members another role first."
        confirmLabel="Delete role"
        loading={remove.isPending}
        onConfirm={() => deleting && remove.mutate(deleting)}
      />
    </SettingsPage>
  );
}

function CreateRoleDialog({
  open,
  onOpenChange,
  roles,
  onCreated,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  roles: RoleInfo[];
  onCreated: (data: RolesData, name: string) => void;
}) {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [copyFrom, setCopyFrom] = useState("sales_agent");
  const create = useMutation({
    mutationFn: () => createRole({ name: name.trim(), description: description.trim(), copy_from: copyFrom }),
    onSuccess: (data) => {
      onCreated(data, name.trim());
      onOpenChange(false);
      setName("");
      setDescription("");
    },
  });
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent title="Create custom role" description="Start from an existing role, then adjust its permissions.">
        <div className="flex flex-col gap-3">
          <label className="block text-table font-medium">
            Name
            <Input className="mt-1.5" maxLength={60} placeholder="Listing Coordinator" value={name} onChange={(e) => setName(e.target.value)} />
          </label>
          <label className="block text-table font-medium">
            Description
            <Input className="mt-1.5" maxLength={200} value={description} onChange={(e) => setDescription(e.target.value)} />
          </label>
          <label className="block text-table font-medium">
            Copy permissions from
            <NativeSelect className="mt-1.5" value={copyFrom} onChange={(e) => setCopyFrom(e.target.value)}>
              {roles
                .filter((r) => r.key !== "owner")
                .map((r) => (
                  <option key={r.key} value={r.key}>
                    {r.name}
                  </option>
                ))}
            </NativeSelect>
          </label>
          {create.error ? <FormAlert error={create.error} /> : null}
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => onOpenChange(false)}>
              Cancel
            </Button>
            <Button loading={create.isPending} disabled={name.trim().length < 2} onClick={() => create.mutate()}>
              Create role
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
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

function RoleMatrix({
  data,
  editing,
  onEdit,
  onChange,
  onDelete,
}: {
  data: RolesData;
  editing: Editing | null;
  onEdit: (role: RoleInfo) => void;
  onChange: (permission: string, value: PermissionChoice) => void;
  onDelete: (role: RoleInfo) => void;
}) {
  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap gap-2">
        {data.roles.map((role) => (
          <Card key={role.key} className={cn("min-w-[180px] flex-1 p-4", editing?.key === role.key && "ring-2 ring-primary/40")}>
            <div className="flex items-center justify-between gap-2">
              <span className="text-body font-semibold">{role.name}</span>
              <Badge tone={role.is_system ? "slate" : "violet"} dot={false}>
                {role.is_system ? "System" : "Custom"}
              </Badge>
            </div>
            <p className="mt-1 text-table text-ink-muted">{role.description || "Custom role"}</p>
            <div className="mt-2 flex items-center justify-between gap-2">
              <span className="text-label text-ink-secondary">
                {role.member_count} member{role.member_count === 1 ? "" : "s"}
              </span>
              {role.can_edit && editing?.key !== role.key ? (
                <span className="flex gap-1">
                  <Button variant="secondary" size="sm" onClick={() => onEdit(role)}>
                    Edit
                  </Button>
                  <Button variant="ghost" size="icon-sm" aria-label={`Delete ${role.name}`} onClick={() => onDelete(role)}>
                    <Trash2 aria-hidden="true" />
                  </Button>
                </span>
              ) : null}
            </div>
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
                    className={cn(
                      "w-36 border-b border-border bg-canvas px-4 py-2.5 text-center font-medium text-ink-secondary",
                      editing?.key === role.key && "bg-info-bg text-ink",
                    )}
                  >
                    {editing?.key === role.key ? editing.name || role.name : role.name}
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
                    const ownerOnly = data.owner_only.includes(row.permission);
                    if (editing?.key === role.key) {
                      return (
                        <td key={role.key} className="border-b border-border bg-info-bg/40 px-2 py-1.5 text-center">
                          {ownerOnly ? (
                            <span className="text-label text-ink-muted">Owner only</span>
                          ) : (
                            <NativeSelect
                              aria-label={`${row.label} for ${editing.name}`}
                              value={editing.permissions[row.permission] ?? "none"}
                              onChange={(e) => onChange(row.permission, e.target.value as PermissionChoice)}
                            >
                              <option value="all">Allowed</option>
                              {data.scopable.includes(row.permission) ? <option value="assigned">Assigned only</option> : null}
                              <option value="none">Not allowed</option>
                            </NativeSelect>
                          )}
                        </td>
                      );
                    }
                    const scope = role.permissions[row.permission];
                    return (
                      <td key={role.key} className="border-b border-border px-4 py-2.5 text-center">
                        {scope === "assigned" ? (
                          <AssignedOnly label />
                        ) : scope === "all" ? (
                          <Allowed locked={ownerOnly} />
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
